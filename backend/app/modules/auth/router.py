from datetime import datetime, timezone
from secrets import compare_digest
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.database import get_session

from . import service
from .models import Account, LoginEvent, LoginSession
from .schemas import ApiError, ChangePassword, Identity, Login

router = APIRouter(
    prefix="/api/v1/auth",
    tags=["身份认证"],
    responses={code: {"model": ApiError} for code in (401, 403, 422, 503)},
)
Database = Annotated[Session, Depends(get_session)]
Token = Annotated[str, Cookie(alias="wood_session")]


def trusted(request: Request, origin: Annotated[str | None, Header()] = None):
    settings = request.app.state.settings
    if (
        not origin
        or origin != settings.web_origin
        or (settings.app_env == "production" and not origin.startswith("https://"))
    ):
        raise HTTPException(403, "请求来源不受信任。")


def authenticated_write(
    request: Request,
    db: Database,
    token: Token = "",
    x_csrf_token: Annotated[str, Header()] = "",
) -> tuple[Account, LoginSession]:
    trusted(request, request.headers.get("origin"))
    pair = service.authenticate(db, token, write=True, allow_pending=True)
    if not compare_digest(
        x_csrf_token.encode(), service.digest("csrf:" + token).encode()
    ):
        raise HTTPException(403, "会话已变化，请刷新页面。")
    return pair


Writer = Annotated[tuple[Account, LoginSession], Depends(authenticated_write)]


def current_account(
    request: Request,
    db: Database,
    token: Token = "",
    x_csrf_token: Annotated[str, Header()] = "",
) -> Account:
    if request.method in ("GET", "HEAD"):
        return service.authenticate(db, token)[0]
    if not token:
        raise HTTPException(401, "请重新登录。")
    db.execute(text("SELECT pg_advisory_xact_lock_shared(5005)"))
    account, _ = authenticated_write(request, db, token, x_csrf_token)
    if account.must_change_password:
        raise HTTPException(403, "请先修改初始密码。")
    return account


def finish(
    request: Request, response: Response, db: Session, result: tuple[Identity, str]
) -> Identity:
    user, token = result
    db.commit()
    response.set_cookie(
        "wood_session",
        token,
        httponly=True,
        secure=request.app.state.settings.app_env == "production",
        samesite="strict",
        path="/",
        max_age=int(service.LIFETIME.total_seconds()),
    )
    return user


@router.post("/login", dependencies=[Depends(trusted)])
def login(
    data: Login, request: Request, response: Response, db: Database, token: Token = ""
) -> Identity:
    return finish(request, response, db, service.login(db, data, token))


@router.get("/me")
def me(db: Database, token: Token = "") -> Identity:
    account, session = service.authenticate(db, token, allow_pending=True)
    return service.identity(db, account, session, token)


@router.post("/change-password")
def change_password(
    data: ChangePassword,
    request: Request,
    response: Response,
    db: Database,
    pair: Writer,
) -> Identity:
    return finish(request, response, db, service.change_password(db, pair[0], data))


@router.post("/logout")
def logout(
    request: Request, response: Response, db: Database, pair: Writer
) -> dict[str, bool]:
    account, session = pair
    session.revoked_at = datetime.now(timezone.utc)
    db.add(LoginEvent(account_id=account.id, action="logout"))
    db.commit()
    response.delete_cookie(
        "wood_session",
        path="/",
        httponly=True,
        secure=request.app.state.settings.app_env == "production",
        samesite="strict",
    )
    return {"ok": True}
