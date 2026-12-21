import secrets
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.modules.access.service import grants

from .models import Account, LoginEvent, LoginSession
from .schemas import ChangePassword, Identity, Login

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe())
LIFETIME = timedelta(hours=8)


def matches(encoded: str, password: str) -> bool:
    try:
        return hasher.verify(encoded, password)
    except VerificationError:
        return False


def digest(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def identity(
    db: Session, account: Account, session: LoginSession, token: str
) -> Identity:
    return Identity(
        **grants(db, account.id).model_dump(),
        id=account.id,
        username=account.username,
        initial_admin=account.initial_admin,
        must_change_password=account.must_change_password,
        expires_at=session.expires_at.astimezone(timezone.utc),
        csrf_token=digest("csrf:" + token),
    )


def issue(db: Session, account: Account, action: str) -> tuple[Identity, str]:
    token = secrets.token_urlsafe(32)
    session = LoginSession(
        account_id=account.id,
        token_digest=digest(token),
        expires_at=datetime.now(timezone.utc) + LIFETIME,
    )
    db.add_all([session, LoginEvent(account_id=account.id, action=action)])
    return identity(db, account, session, token), token


def login(db: Session, data: Login, previous: str) -> tuple[Identity, str]:
    account = db.scalar(
        select(Account).where(Account.username == data.username).with_for_update()
    )
    valid = matches(
        account.password_hash if account else DUMMY_HASH,
        data.password.get_secret_value(),
    )
    if not account or not valid or not account.enabled:
        db.add(
            LoginEvent(
                account_id=account.id if account else None, action="login_failed"
            )
        )
        db.commit()  # 保留失败事件，再向调用方返回统一错误。
        raise HTTPException(401, "账号或密码错误，或账号已停用。")
    if previous:
        db.execute(
            update(LoginSession)
            .where(
                LoginSession.token_digest == digest(previous),
                LoginSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(timezone.utc))
        )
    return issue(db, account, "login")


def authenticate(
    db: Session, token: str, *, write: bool = False, allow_pending: bool = False
) -> tuple[Account, LoginSession]:
    if not token:
        raise HTTPException(401, "请重新登录。")
    # 与登录、重置保持相同的锁顺序。等到账号锁后再读会话撤销状态。
    query = (
        select(Account)
        .join(LoginSession)
        .where(LoginSession.token_digest == digest(token), Account.enabled)
    )
    account = db.scalar(query.with_for_update(of=Account) if write else query)
    lookup = select(LoginSession).where(
        LoginSession.token_digest == digest(token), LoginSession.revoked_at.is_(None)
    )
    session = db.scalar(lookup.with_for_update() if write else lookup)
    if not account or not session or session.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(401, "请重新登录。")
    if account.must_change_password and not allow_pending:
        raise HTTPException(403, "请先修改初始密码。")
    return account, session


def change_password(
    db: Session, account: Account, data: ChangePassword
) -> tuple[Identity, str]:
    current = data.current_password.get_secret_value()
    new = data.new_password.get_secret_value()
    if not matches(account.password_hash, current):
        raise HTTPException(422, {"current_password": "当前密码不正确。"})
    if current == new:
        raise HTTPException(422, {"new_password": "新密码须与当前密码不同。"})
    account.password_hash = hasher.hash(new)
    account.must_change_password = False
    db.flush()  # 先由数据库触发器撤销所有旧会话，再签发新会话。
    return issue(db, account, "password_changed")
