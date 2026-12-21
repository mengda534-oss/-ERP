from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import make_url

from app.core.config import Settings
from app.core.database import ALEMBIC_INI, managed_engine


def validated_target(settings: Settings):
    if not settings.test_database_url:
        raise ValueError("请配置 TEST_DATABASE_URL")
    target = make_url(settings.test_database_url.get_secret_value())
    if (target.database, target.username) != ("erp_test", "erp_test") or target.query:
        raise ValueError("需要专用测试库和账号")
    if settings.database_url:
        dev = make_url(settings.database_url.get_secret_value())
        if dev.database == target.database or dev.username == target.username:
            raise ValueError("开发库和测试库必须分离")
    return target


def check_identity(connection, expected):
    actual = connection.exec_driver_sql("SELECT current_database(), current_user").one()
    if actual != (expected, "erp_test"):
        raise ValueError("实际数据库或账号与测试配置不符")


@pytest.fixture
def database():
    settings = Settings()
    target = validated_target(settings)
    name = f"erp_test_{uuid4().hex}"
    with managed_engine(settings.test_database_url) as admin, admin.connect() as conn:
        conn.execution_options(isolation_level="AUTOCOMMIT")
        check_identity(conn, "erp_test")
        conn.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
        try:
            url = target.set(database=name).render_as_string(hide_password=False)
            address = SecretStr(url)
            with managed_engine(address) as engine:
                with engine.connect() as check:
                    check_identity(check, name)
                yield address, engine
        finally:
            check_identity(conn, "erp_test")
            conn.exec_driver_sql(f'DROP DATABASE "{name}"')


@pytest.fixture
def migrated(database):
    config = Config(str(ALEMBIC_INI))
    with database[1].connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    return database
