from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import Request
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.orm import Session

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def database_engine(address: SecretStr | None) -> Engine:
    if not address:
        raise ValueError("请配置 DATABASE_URL")
    url = make_url(address.get_secret_value())
    if url.drivername != "postgresql+psycopg":
        raise ValueError("数据库连接必须使用 postgresql+psycopg")
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_timeout=2,
        hide_parameters=True,
        connect_args={"connect_timeout": 2},
    )


@contextmanager
def managed_engine(address):
    engine = database_engine(address)
    try:
        yield engine
    finally:
        engine.dispose()


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise


def database_ready(engine: Engine) -> bool:
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    with engine.connect() as connection:
        connection.exec_driver_sql("SET LOCAL statement_timeout = '2s'")
        versions = MigrationContext.configure(connection).get_current_heads()
        return versions == (head,)
