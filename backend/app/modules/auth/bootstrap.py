import getpass
import sys
from uuid import uuid4

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import managed_engine
from app.modules.access.service import audit

from .models import Account, LoginEvent
from .schemas import Password, Username
from .service import hasher


def initialize(db: Session, username: str, password: str) -> bool:
    name = TypeAdapter(Username).validate_python(username)
    secret = TypeAdapter(Password).validate_python(password)
    with db.begin():
        if db.scalar(select(Account.id).limit(1)) is not None:
            return False
        account_id = db.scalar(
            insert(Account)
            .values(
                username=name,
                password_hash=hasher.hash(secret.get_secret_value()),
                initial_admin=True,
            )
            .on_conflict_do_nothing()
            .returning(Account.id)
        )
        if account_id is None:
            return False
        db.execute(
            text("INSERT INTO account_roles VALUES (:id,'admin')"), {"id": account_id}
        )
        audit(
            db,
            actor=account_id,
            request_id=uuid4().hex,
            action="account.bootstrap",
            target_type="account",
            target_id=str(account_id),
            revision=1,
            reason="首次初始化",
            before={"roles": []},
            after={"roles": ["admin"]},
        )
        db.add(LoginEvent(account_id=account_id, action="initialized"))
        return True


def main():
    if not sys.stdin.isatty():
        sys.exit("请在本机交互终端执行。")
    username = input("管理员账号（英文、数字、点、横线或下划线）：")
    password = getpass.getpass("临时密码（12～128 位）：")
    if password != getpass.getpass("再次输入临时密码："):
        sys.exit("两次密码不一致。")
    try:
        with managed_engine(Settings().database_url) as engine, Session(engine) as db:
            if not initialize(db, username, password):
                sys.exit("已有账号，初始化已关闭。")
    except ValidationError:
        sys.exit("请检查账号格式或密码长度。")
    except (SQLAlchemyError, ValueError):
        sys.exit("请检查数据库配置和迁移版本。")
    print("管理员已创建，请登录并修改密码。")


if __name__ == "__main__":
    main()
