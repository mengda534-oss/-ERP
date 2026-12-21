import logging
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Annotated

from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.main import create_app
from app.modules.auth.bootstrap import initialize, main
from app.modules.auth.models import Account, LoginEvent, LoginSession
from app.modules.auth.router import current_account

ORIGIN = "https://wood.test"
AUTH = "/api/v1/auth/"
PASSWORD = "test-only-password"


def test_bootstrap_command(migrated, monkeypatch, capsys):
    address, engine = migrated
    monkeypatch.setenv("DATABASE_URL", address.get_secret_value())
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)
    monkeypatch.setattr("builtins.input", lambda _: "Wood")
    monkeypatch.setattr("getpass.getpass", lambda _: PASSWORD)
    main()
    output = capsys.readouterr().out
    assert "管理员已创建" in output and PASSWORD not in output
    with Session(engine) as db:
        account = db.scalars(select(Account)).one()
        assert account.username == "wood" and account.must_change_password


def test_single_admin(migrated):
    _, engine = migrated
    barrier = Barrier(2)

    def create(name):
        with Session(engine) as db:
            barrier.wait(timeout=10)
            return initialize(db, name, PASSWORD)

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(create, ["one", "two"])) == [False, True]
    with Session(engine) as db:
        assert not initialize(db, "third", PASSWORD)
        assert db.scalars(select(Account)).one().initial_admin
        assert db.scalars(select(LoginEvent)).one().action == "initialized"


def test_authentication(migrated, caplog):
    address, engine = migrated
    caplog.set_level(logging.INFO)
    app = create_app(
        Settings(database_url=address, web_origin=ORIGIN, app_env="production")
    )

    @app.get("/protected")
    def protected(user: Annotated[Account, Depends(current_account)]):
        return user.username

    with Session(engine) as db, TestClient(app, base_url=ORIGIN) as client:
        assert initialize(db, " Admin ", PASSWORD)

        def post(action, body=None, csrf="", origin=ORIGIN):
            return client.post(
                AUTH + action,
                json=body,
                headers={"Origin": origin, "X-CSRF-Token": csrf},
            )

        def me():
            return client.get(AUTH + "me")

        credentials = {"username": "ADMIN", "password": PASSWORD}
        assert (
            post("login", credentials, origin="https://other.test").status_code == 403
        )
        assert post("login", dict(credentials, password="wrong")).status_code == 401
        assert post("login", dict(credentials, username="unknown")).status_code == 401
        response = post("login", credentials)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        for flag in [
            "Secure",
            "HttpOnly",
            "SameSite=strict",
            "Path=/",
            "Max-Age=28800",
        ]:
            assert flag in response.headers["set-cookie"]
        first = response.json()
        assert first["must_change_password"] and first == me().json()
        assert client.get("/protected").status_code == 403
        csrf = first["csrf_token"]
        token = client.cookies.get("wood_session")
        assert post("logout").status_code == 403
        assert post("logout", csrf=csrf, origin="https://other.test").status_code == 403
        change = {"current_password": PASSWORD, "new_password": PASSWORD + "2"}
        for invalid in [
            dict(change, current_password="wrong"),
            dict(change, new_password=PASSWORD),
            dict(change, new_password="short"),
        ]:
            error = post("change-password", invalid, csrf)
            assert (
                error.status_code == 422
                and error.json()["fields"]
                and PASSWORD not in error.text
            )
        client.cookies.clear()
        second = post("login", credentials).json()
        result = post("change-password", change, second["csrf_token"]).json()
        assert not result["must_change_password"] and result == me().json()
        assert client.get("/protected").json() == "admin"
        assert post("logout", csrf=csrf).status_code == 403
        assert post("logout", csrf=result["csrf_token"]).status_code == 200
        assert me().status_code == 401
        client.cookies.set("wood_session", token)
        assert me().status_code == 401
        client.cookies.clear()
        assert post("login", credentials).status_code == 401
        credentials["password"] = change["new_password"]
        assert post("login", credentials).status_code == 200
        db.execute(update(LoginSession).values(expires_at=func.now()))
        db.commit()
        assert me().status_code == 401
        assert post("login", credentials).status_code == 200

        db.execute(
            text(
                "INSERT INTO accounts(username,password_hash) SELECT 'backup',password_hash FROM accounts"
            )
        )
        db.execute(
            text(
                "INSERT INTO account_roles SELECT id,'admin' FROM accounts WHERE username='backup'"
            )
        )
        for enabled in [False, True]:
            db.execute(
                update(Account)
                .where(Account.username == "admin")
                .values(enabled=enabled)
            )
            db.commit()
            assert me().status_code == 401
            if not enabled:
                assert post("login", credentials).status_code == 401
        assert db.scalars(select(LoginEvent.action)).all().count("login_failed") == 4
        assert db.scalar(select(Account.password_hash)).startswith("$argon2id$")
        assert token not in db.scalars(select(LoginSession.token_digest)).all()
        for sensitive in [PASSWORD, token, csrf, "$argon2id$"]:
            assert sensitive not in caplog.text
