from datetime import datetime
from typing import Annotated, Generic, TypeVar

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import text

from app.modules.auth.models import Account
from app.modules.auth.router import Database, current_account
from app.modules.auth.schemas import ApiError

from .service import PermissionChange, RoleChange, assign, configure, grants

router = APIRouter(
    prefix="/api/v1",
    tags=["授权与审计"],
    responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 422, 503)},
)


def require(capability: str):
    def check(db: Database, account: Annotated[Account, Depends(current_account)]):
        grants(db, account.id).require(capability)
        return account.id

    return Depends(check)


def lock_policy(db: Database):
    # 授权更新先串行化，再进入 current_account 锁账号并重新读取权限。
    db.execute(text("SELECT pg_advisory_xact_lock(5005)"))


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class Pagination(BaseModel):
    page: int = 1
    page_size: int = 20


def pagination(
    page: int = Query(1, ge=1, le=10000000), page_size: int = Query(20, ge=1, le=100)
):
    return Pagination(page=page, page_size=page_size)


Paging = Annotated[Pagination, Depends(pagination)]


class AccountInfo(BaseModel):
    id: int
    username: str
    enabled: bool
    revision: int
    roles: list[str]
    position_role: str | None


class Option(BaseModel):
    code: str
    name: str
    scope: str
    enabled: bool


class Role(BaseModel):
    code: str
    name: str
    revision: int
    options: list[Option]


class Event(BaseModel):
    id: int
    actor_id: int
    actor: str
    created_at: datetime
    action: str
    target_type: str
    target_id: str
    request_id: str
    revision: int
    reason: str
    before: dict[str, list[str]]
    after: dict[str, list[str]]


def page_of(db, query, params, paging, order):
    total = db.scalar(text(f"SELECT count(*) FROM ({query}) matches"), params)
    rows = (
        db.execute(
            text(f"{query} ORDER BY {order} LIMIT :limit OFFSET :offset"),
            dict(
                params,
                limit=paging.page_size,
                offset=(paging.page - 1) * paging.page_size,
            ),
        )
        .mappings()
        .all()
    )
    return dict(items=rows, total=total, **paging.model_dump())


@router.get("/accounts")
def accounts(
    db: Database,
    paging: Paging,
    actor: int = require("accounts.manage"),
    username: str = Query("", max_length=64),
) -> Page[AccountInfo]:
    return page_of(
        db,
        """SELECT a.id,a.username,a.enabled,a.revision,
        (SELECT p.role FROM employees e JOIN positions p ON p.id=e.position_id WHERE e.account_id=a.id) position_role,
        ARRAY(SELECT role FROM account_roles WHERE account_id=a.id ORDER BY role) roles
        FROM accounts a WHERE strpos(a.username,lower(:username))>0""",
        {"username": username},
        paging,
        "a.id",
    )


@router.get("/roles")
def roles(db: Database, actor: int = require("permissions.manage")) -> Page[Role]:
    rows = (
        db.execute(
            text("""SELECT r.code,r.name,r.revision,jsonb_agg(jsonb_build_object(
        'code',c.code,'name',c.name,'scope',g.scope,'enabled',g.enabled) ORDER BY c.code) options
        FROM roles r JOIN role_capabilities g ON g.role=r.code JOIN capabilities c ON c.code=g.capability
        GROUP BY r.code ORDER BY r.code""")
        )
        .mappings()
        .all()
    )
    return Page[Role](items=rows, total=len(rows), page=1, page_size=len(rows))


@router.get("/audit-events")
def events(
    db: Database,
    paging: Paging,
    actor: int = require("audit.read"),
    action: str = Query("", max_length=64),
    actor_id: int | None = Query(None, gt=0, le=2**63 - 1),
    target_id: str = Query("", max_length=64),
) -> Page[Event]:
    query = "SELECT e.*,a.username actor FROM audit_events e JOIN accounts a ON a.id=e.actor_id WHERE true"
    params = {}
    for key, value in {
        "action": action,
        "actor_id": actor_id,
        "target_id": target_id,
    }.items():
        if value:
            query += f" AND e.{key}=:{key}"
            params[key] = value
    return page_of(db, query, params, paging, "e.created_at DESC,e.id DESC")


@router.put("/accounts/{id}/roles", dependencies=[Depends(lock_policy)])
def update_roles(
    id: int,
    change: RoleChange,
    db: Database,
    request: Request,
    actor: int = require("accounts.manage"),
) -> dict[str, bool]:
    assign(db, actor, request.state.request_id, id, change)
    db.commit()
    return {"ok": True}


@router.put("/roles/{code}/capabilities", dependencies=[Depends(lock_policy)])
def update_permissions(
    code: str,
    change: PermissionChange,
    db: Database,
    request: Request,
    actor: int = require("permissions.manage"),
) -> dict[str, bool]:
    configure(db, actor, request.state.request_id, code, change)
    db.commit()
    return {"ok": True}
