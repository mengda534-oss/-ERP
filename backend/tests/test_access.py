import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, Table, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import ALEMBIC_INI
from app.main import create_app
from app.modules.access.scope import Relations, approval, detail, scoped
from app.modules.access.service import audit, grants
from app.modules.auth.bootstrap import initialize
from app.modules.auth.models import Account
from app.modules.auth.service import hasher

API = "/api/v1/"
PASSWORD = "temporary-example"
ORIGIN = "http://127.0.0.1:5173"


def login(client, name):
    response = client.post(
        API + "auth/login",
        headers={"origin": ORIGIN},
        json={"username": name, "password": PASSWORD},
    )
    assert response.status_code == 200
    client.headers.update(
        {"origin": ORIGIN, "X-CSRF-Token": response.json()["csrf_token"]}
    )
    return response.json()


def test_existing_admin(database):
    address, engine = database
    cfg = Config(str(ALEMBIC_INI))
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "0002")
        conn.execute(
            text(
                "INSERT INTO accounts(username,password_hash,initial_admin,must_change_password) VALUES ('old',:hash,true,false),('other',:hash,false,false)"
            ),
            {"hash": hasher.hash(PASSWORD)},
        )
        conn.commit()
        command.upgrade(cfg, "head")
        command.upgrade(cfg, "head")
        with TestClient(
            create_app(Settings(database_url=address, web_origin=ORIGIN))
        ) as client:
            assert login(client, "old")["roles"] == {"admin": "系统管理员"}
            assert client.get(API + "accounts").json()["total"] == 2
            assert login(client, "other")["roles"] == {}
        command.downgrade(cfg, "0002")
        assert conn.scalar(text("SELECT count(*) FROM accounts")) == 2


@pytest.fixture
def users(migrated):
    address, engine = migrated
    with Session(engine) as db:
        assert initialize(db, "admin", PASSWORD)
        db.execute(text("UPDATE accounts SET must_change_password=false"))
        db.add(
            Account(
                username="user",
                password_hash=hasher.hash(PASSWORD),
                must_change_password=False,
            )
        )
        db.commit()
    settings = Settings(database_url=address, web_origin=ORIGIN)
    with (
        TestClient(create_app(settings)) as admin,
        TestClient(create_app(settings)) as user,
    ):
        assert set(login(admin, "admin")["capabilities"]) == {
            "accounts.manage",
            "permissions.manage",
            "audit.read",
        }
        yield admin, user, engine


def assign(client, roles, revision=1, target=2):
    return client.put(
        API + f"accounts/{target}/roles",
        json={"roles": roles, "revision": revision, "reason": "岗位调整"},
    )


def test_contract_and_revoke(users, caplog):
    admin, user, engine = users
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    schema = admin.get("/openapi.json").json()
    assert {"roles", "capabilities", "scopes"} <= set(
        schema["components"]["schemas"]["Identity"]["required"]
    )
    assert "409" in schema["paths"][API + "accounts/{id}/roles"]["put"]["responses"]
    for path in ["audit-events", "roles", "accounts"]:
        error = user.get(API + path)
        assert (
            error.status_code == 401
            and error.json()["request_id"] == error.headers["x-request-id"]
        )
    assert assign(user, []).status_code == 401
    login(user, "user")
    assert assign(user, ["admin"]).status_code == 403
    assert user.get(API + "audit-events").status_code == 403
    assert assign(admin, ["unknown"]).status_code == 422
    assert assign(admin, [], target=999).status_code == 404
    assert assign(admin, ["employee", "admin"]).status_code == 200
    assert user.get(API + "audit-events").status_code == 200
    assert assign(admin, []).status_code == 409
    result = assign(admin, ["finance", "pm"], 2)
    assert result.status_code == 200
    assert user.get(API + "audit-events").status_code == 403
    assert assign(user, ["admin"], 3).status_code == 403
    me = user.get(API + "auth/me").json()
    assert set(me["scopes"]["project.read"]) == {"lead", "member"}
    assert (
        me["scopes"]["project.edit"] == ["lead"] and "rate.edit" in me["capabilities"]
    )
    assert "settlement.correct" not in me["capabilities"]
    change = {"capabilities": ["cost.read"], "revision": 1, "reason": "制度调整"}
    assert admin.put(API + "roles/admin/capabilities", json=change).status_code == 403
    assert admin.put(API + "roles/finance/capabilities", json=change).status_code == 200
    assert "rate.read" not in user.get(API + "auth/me").json()["capabilities"]
    events = admin.get(
        API + "audit-events?action=account.roles&actor_id=1&target_id=2&page_size=1"
    ).json()
    assert events["total"] == 2 and len(events["items"]) == 1
    event = events["items"][0]
    assert event["before"] == {"roles": ["admin", "employee"]} and event["after"] == {
        "roles": ["finance", "pm"]
    }
    assert (
        event["revision"] == 3 and event["request_id"] == result.headers["x-request-id"]
    )
    with engine.begin() as conn:
        conn.execute(text("UPDATE accounts SET enabled=false WHERE id=2"))
    assert user.get(API + "auth/me").status_code == 401
    with engine.begin() as conn, pytest.raises(IntegrityError):
        conn.execute(text("UPDATE accounts SET enabled=false WHERE id=1"))
    assert assign(admin, [], target=1).status_code == 409
    with Session(engine) as db:
        audit(
            db,
            actor=1,
            action="test",
            request_id="test",
            target_type="account",
            target_id="1",
            revision=1,
            reason="岗位调整",
            before={"password": PASSWORD, "csrf_token": me["csrf_token"]},
            after={"roles": ["pm", PASSWORD], "cookie": PASSWORD},
        )
        db.commit()
    history = admin.get(API + "audit-events")
    assert history.json()["items"][0]["after"] == {"roles": ["pm"]}
    for secret in [
        PASSWORD,
        "$argon2id$",
        user.cookies.get("wood_session"),
        me["csrf_token"],
        "postgresql+psycopg",
    ]:
        assert secret not in history.text + caplog.text


def test_audit_rollback(users):
    admin, _, engine = users
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT reject CHECK (false) NOT VALID"
            )
        )
    assert assign(admin, ["admin"]).status_code == 503
    record = admin.get(API + "accounts?username=user").json()["items"][0]
    assert record["roles"] == [] and record["revision"] == 1


@pytest.mark.parametrize("cross", [True, False])
def test_concurrent_revoke(users, cross):
    admin, user, engine = users
    assert assign(admin, ["admin"]).status_code == 200
    login(user, "user")
    barrier = Barrier(2)

    def remove(client):
        target = 2 if (client is admin) == cross else 1
        barrier.wait(timeout=5)
        return assign(client, [], target, target).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(remove, [admin, user])) == [200, 403 if cross else 409]
    with engine.connect() as conn:
        assert (
            conn.scalar(text("SELECT count(*) FROM account_roles WHERE role='admin'"))
            == 1
        )
        assert conn.scalar(text("SELECT count(*) FROM audit_events")) == 3


def test_scoped_queries(users):
    admin, _, engine = users
    with Session(engine) as db:
        db.execute(
            text("""CREATE TEMP TABLE records AS SELECT * FROM (VALUES
            (1,2,1,0,2,2),(2,3,1,0,2,0),(3,4,2,1,9,2),(4,5,2,2,9,0),(5,6,2,0,9,0)
        ) AS data(id,applicant_id,department,depth,leader,member)""")
        )
        records = Table("records", MetaData(), autoload_with=db.connection())
        c = records.c
        rel = Relations(
            c.applicant_id == 2,
            c.department == 1,
            c.depth == 1,
            c.depth > 1,
            c.leader == 2,
            c.member == 2,
        )

        def visible(action):
            return scoped(db, 2, select(records), action, rel).order_by(c.id)

        assert assign(admin, ["employee"]).status_code == 200
        assert list(db.scalars(visible("people.read"))) == [1]
        projects = visible("project.read")
        assert list(db.scalars(projects)) == [1, 2, 3]
        assert db.scalar(select(func.count()).select_from(projects.subquery())) == 3
        assert list(db.scalars(projects.offset(2).limit(2))) == [3]
        assert detail(db, projects.where(c.id == 3)).id == 3
        assert assign(admin, ["pm"], 2).status_code == 200
        assert list(db.scalars(visible("people.read"))) == [1, 2, 3, 4]
        assert list(db.scalars(visible("project.edit"))) == [1, 2]
        assert "rate.read" not in grants(db, 2).capabilities
        with pytest.raises(HTTPException) as exc:
            detail(db, visible("project.read").where(c.id == 3))
        assert exc.value.status_code == 404
        with pytest.raises(HTTPException) as exc:
            approval(db, 2, select(records).where(c.id == 1), rel)
        assert exc.value.status_code == 403
        assert approval(db, 2, select(records).where(c.id == 2), rel).id == 2
        assert assign(admin, ["pm", "gm"], 3).status_code == 200
        assert list(db.scalars(visible("warning.ack"))) == [1, 2, 3, 4, 5]
        assert list(db.scalars(visible("project.edit"))) == [1, 2]
        assert assign(admin, [], 4).status_code == 200
        with pytest.raises(HTTPException) as exc:
            visible("project.read")
        assert exc.value.status_code == 403
