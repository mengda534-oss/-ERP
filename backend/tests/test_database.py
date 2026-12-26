import logging
import socket
from time import monotonic
from typing import Annotated

import pytest
from alembic import command
from alembic.config import Config
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import ALEMBIC_INI, get_session
from app.main import create_app
from tests.conftest import check_identity, validated_target

READY = "/api/v1/ready"
HEALTH = "/api/v1/health"


def assert_unavailable(client):
    response = client.get(READY)
    assert response.status_code == 503
    error = response.json()
    assert error["request_id"]
    assert error == {
        "code": "not_ready",
        "message": "数据库尚未就绪",
        "request_id": error["request_id"],
    }
    assert client.get(HEALTH).json() == {"status": "ok"}
    return error["request_id"]


def test_baseline_and_recovery(database):
    address, engine = database
    config = Config(str(ALEMBIC_INI))
    app = create_app(Settings(database_url=address))
    with TestClient(app) as client, engine.connect() as conn:
        config.attributes["connection"] = conn
        assert inspect(conn).get_table_names() == []
        conn.commit()
        assert_unavailable(client)
        command.upgrade(config, "0001")
        assert inspect(conn).get_table_names() == ["alembic_version"]
        conn.commit()
        assert_unavailable(client)
        for _ in range(2):
            command.upgrade(config, "head")
            assert sorted(inspect(conn).get_table_names()) == [
                "account_roles",
                "accounts",
                "alembic_version",
                "assignment_history",
                "audit_events",
                "branches",
                "budget_confirmations",
                "budget_lines",
                "budget_versions",
                "capabilities",
                "companies",
                "contacts",
                "contract_revisions",
                "contracts",
                "cost_categories",
                "customer_transfers",
                "customers",
                "departments",
                "employees",
                "handovers",
                "login_events",
                "milestones",
                "monthly_baselines",
                "monthly_settlements",
                "positions",
                "project_budgets",
                "project_cost_records",
                "project_history",
                "project_income_records",
                "project_members",
                "project_stages",
                "projects",
                "role_capabilities",
                "roles",
                "sessions",
                "settlement_lines",
                "stage_templates",
            ]
            assert conn.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalars().all() == ["0008"]
            conn.commit()
            response = client.get(READY)
            assert response.status_code == 200
            assert response.json() == {"status": "ready"}
        command.downgrade(config, "0001")
        assert inspect(conn).get_table_names() == ["alembic_version"]
        conn.commit()
        command.downgrade(config, "base")
        assert_unavailable(client)
        command.upgrade(config, "head")
        assert client.get(READY).status_code == 200
        assert app.state.engine.pool.checkedout() == 0


def test_transactions_and_release(database):
    address, engine = database
    app = create_app(Settings(database_url=address))
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE sample (id integer PRIMARY KEY)")

    with Session(engine) as observer:

        def rows():
            return observer.scalars(text("SELECT id FROM sample ORDER BY id")).all()

        @app.post("/sample/{number}")
        def write(number: int, session: Annotated[Session, Depends(get_session)]):
            with session.begin():
                assert session.scalar(
                    text("SELECT pg_backend_pid()")
                ) != observer.scalar(text("SELECT pg_backend_pid()"))
                session.execute(text("INSERT INTO sample VALUES (:id)"), {"id": number})
                assert number not in rows()
                if number == 2:
                    raise RuntimeError("模拟审计失败")
            return number

        with TestClient(app) as client:
            assert client.post("/sample/1").json() == 1
            assert rows() == [1]
            assert app.state.engine.pool.checkedout() == 0
            with pytest.raises(RuntimeError, match="模拟审计失败"):
                client.post("/sample/2")
            assert rows() == [1]
            assert app.state.engine.pool.checkedout() == 0
            with engine.connect() as third:
                assert third.exec_driver_sql(
                    "SELECT id FROM sample"
                ).scalars().all() == [1]


def test_refuse_unsafe_targets(database):
    settings = Settings()
    for target in (
        None,
        settings.database_url,
        SecretStr("postgresql+psycopg://erp_test@localhost/erp_dev"),
    ):
        with pytest.raises(ValueError):
            validated_target(Settings(test_database_url=target))
    with pytest.raises(ValueError):
        validated_target(Settings(database_url=settings.test_database_url))
    with database[1].connect() as conn, pytest.raises(ValueError):
        check_identity(conn, "erp_test")


def test_unconfigured():
    with TestClient(create_app(Settings(database_url=None))) as client:
        assert_unavailable(client)


@pytest.mark.parametrize("listening", [False, True], ids=["refused", "stalled"])
def test_connection_timeout_and_redaction(caplog, listening):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    # A listening socket accepts TCP but never completes PostgreSQL negotiation.
    with socket.socket() as stalled:
        stalled.bind(("127.0.0.1", 0))
        if listening:
            stalled.listen()
        port = stalled.getsockname()[1]
        url = f"postgresql+psycopg://hidden_user:hidden_password@127.0.0.1:{port}/hidden_db"
        with TestClient(create_app(Settings(database_url=SecretStr(url)))) as client:
            started = monotonic()
            request_id = assert_unavailable(client)
            assert monotonic() - started < 4
    assert f"request_id={request_id} status=503" in caplog.text
    assert "hidden_" not in caplog.text
    assert "postgresql+psycopg" not in caplog.text
