from fastapi import APIRouter, Query, Request

from app.modules.access.router import require
from app.modules.auth.router import Database
from app.modules.auth.schemas import ApiError
from app.modules.people.schemas import Id

from . import schemas as s
from . import service

router = APIRouter(
    prefix="/api/v1",
    tags=["项目预算"],
    responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 422, 503)},
)
read = require("margin.read")
edit = require("budget.edit")
confirm = require("budget.confirm")


@router.get("/projects/{id}/budgets")
def workspace(
    id: Id,
    db: Database,
    version_id: int | None = Query(default=None, ge=1),
    actor: int = read,
) -> s.Workspace:
    return service.workspace(db, actor, id, version_id)


@router.post("/projects/{id}/budgets")
def create(
    id: Id, data: s.Create, db: Database, request: Request, actor: int = edit
) -> s.Created:
    return service.create(db, actor, request, id, data)


@router.patch("/budgets/{id}")
def save(
    id: Id, data: s.Save, db: Database, request: Request, actor: int = edit
) -> s.Saved:
    return service.save(db, actor, request, id, data)


@router.post("/budgets/{id}/confirm")
def confirm(
    id: Id, data: s.Confirm, db: Database, request: Request, actor: int = confirm
) -> s.Confirmed:
    return service.confirm(db, actor, request, id, data)
