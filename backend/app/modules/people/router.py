from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import column, func, or_, select, text

from app.core.numbering import NumberedResult, number_order
from app.modules.access.router import Page, Paging, lock_policy, require
from app.modules.access.scope import detail
from app.modules.access.service import Change, check_revision
from app.modules.auth.models import Account
from app.modules.auth.router import Database, current_account
from app.modules.auth.schemas import ApiError

from .schemas import (
    Assignment,
    Employee,
    EmployeeChange,
    EmployeeCreate,
    Id,
    Kind,
    Organization,
    Rename,
    Reset,
    Saved,
    UnitCreate,
)
from .service import change_account, execute, record, save_employee, visible

router = APIRouter(
    prefix="/api/v1",
    tags=["组织员工"],
    responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 422, 503)},
)
manage = require("accounts.manage")


def directory_reader(db: Database):
    # Keep grant checks, visible counts and rows on the same side of a transfer.
    db.execute(text("SELECT pg_advisory_xact_lock_shared(5005)"))


current = Depends(current_account)
read = [Depends(directory_reader)]
write = [Depends(lock_policy)]


@router.get("/organization")
def organization(db: Database, actor: int = manage) -> Organization:
    result = {
        kind: db.execute(text(f"SELECT * FROM {kind} ORDER BY id")).mappings().all()
        for kind in ("companies", "branches", "departments", "positions")
    }
    managers = (
        text("SELECT id,number,number || ' · ' || name label FROM employees")
        .columns(column("id"), column("number"), column("label"))
        .subquery()
    )
    result["managers"] = (
        db.execute(
            select(managers.c.id, managers.c.label).order_by(
                *number_order(managers.c.number)
            )
        )
        .mappings()
        .all()
    )
    result["accounts"] = (
        db.execute(
            text(
                "SELECT id,username label FROM accounts WHERE enabled AND NOT EXISTS (SELECT FROM employees WHERE account_id=accounts.id) ORDER BY username"
            )
        )
        .mappings()
        .all()
    )
    return result


@router.post("/organization/{kind}", dependencies=write)
def create_unit(
    kind: Kind, data: UnitCreate, db: Database, request: Request, actor: int = manage
) -> Saved:
    if (kind == "positions") != bool(data.role) or (
        kind != "departments" and data.branch_id
    ):
        raise HTTPException(422, "请检查岗位角色和分支。")
    columns = ["name"]
    if kind == "positions":
        columns.append("role")
    if kind == "departments":
        columns.append("branch_id")
    row = execute(
        db,
        f"INSERT INTO {kind} ({','.join(columns)}) VALUES (:{',:'.join(columns)}) RETURNING *",
        data.model_dump(),
    )
    record(db, actor, request, kind, "organization.create", row, "制度调整")
    db.commit()
    return row


@router.patch("/organization/{kind}/{id}", dependencies=write)
def rename(
    kind: Kind,
    id: Id,
    data: Rename,
    db: Database,
    request: Request,
    actor: int = manage,
) -> Saved:
    old = (
        db.execute(text(f"SELECT * FROM {kind} WHERE id=:id FOR UPDATE"), {"id": id})
        .mappings()
        .one_or_none()
    )
    check_revision(old and old["revision"], data)
    row = execute(
        db,
        f"UPDATE {kind} SET name=:name,revision=revision+1 WHERE id=:id RETURNING *",
        {"name": data.name, "id": id},
    )
    record(db, actor, request, kind, "organization.rename", row, data.reason, old)
    db.commit()
    return row


@router.get("/employees", response_model_exclude_unset=True, dependencies=read)
def employees(
    db: Database,
    paging: Paging,
    account: Account = current,
    q: str = Query("", max_length=80),
) -> Page[Employee]:
    staff = visible(db, account.id).subquery()
    query = select(staff).where(
        or_(
            func.strpos(staff.c.name, q) > 0, func.strpos(staff.c.number, q.upper()) > 0
        )
    )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = (
        db.execute(
            query.order_by(*number_order(staff.c.number))
            .limit(paging.page_size)
            .offset((paging.page - 1) * paging.page_size)
        )
        .mappings()
        .all()
    )
    return dict(items=items, total=total, **paging.model_dump())


@router.get("/employees/{id}", response_model_exclude_unset=True, dependencies=read)
def employee(id: Id, db: Database, account: Account = current) -> Employee:
    staff = visible(db, account.id).subquery()
    return detail(db, select(staff).where(staff.c.id == id))._mapping


@router.get("/employees/{id}/history")
def history(id: Id, db: Database, actor: int = manage) -> list[Assignment]:
    rows = (
        db.execute(
            text(
                "SELECT * FROM assignment_history WHERE employee_id=:id ORDER BY revision DESC"
            ),
            {"id": id},
        )
        .mappings()
        .all()
    )
    if not rows:
        raise HTTPException(404, "记录不可用。")
    return rows


@router.post("/employees", dependencies=write)
def create_employee(
    data: EmployeeCreate, db: Database, request: Request, actor: int = manage
) -> NumberedResult:
    return save_employee(db, actor, request, data)


@router.patch("/employees/{id}", dependencies=write)
def update_employee(
    id: Id, data: EmployeeChange, db: Database, request: Request, actor: int = manage
) -> Saved:
    return save_employee(db, actor, request, data, id)


@router.post("/accounts/{id}/disable", dependencies=write)
def disable(
    id: Id, data: Change, db: Database, request: Request, actor: int = manage
) -> Saved:
    return change_account(db, actor, request, id, data)


@router.post("/accounts/{id}/reset-password", dependencies=write)
def reset(
    id: Id, data: Reset, db: Database, request: Request, actor: int = manage
) -> Saved:
    return change_account(db, actor, request, id, data)
