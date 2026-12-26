from fastapi import APIRouter, Query, Request

from app.modules.access.router import require
from app.modules.auth.router import Database
from app.modules.auth.schemas import ApiError
from app.modules.people.schemas import Id

from . import schemas as s
from . import service

router = APIRouter(
    prefix="/api/v1",
    tags=["月度决算"],
    responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 422, 503)},
)
read = require("margin.read")
edit = require("settlement.edit")
confirm = require("settlement.confirm")
correct = require("settlement.correct")


@router.get("/projects/{id}/settlements")
def workspace(
    id: Id,
    db: Database,
    year: int | None = Query(default=None, ge=2000, le=2200),
    month: int | None = Query(default=None, ge=1, le=12),
    settlement_id: int | None = Query(default=None, ge=1),
    actor: int = read,
) -> s.Workspace:
    return service.workspace(db, actor, id, year, month, settlement_id)


@router.post("/projects/{id}/settlements")
def create(
    id: Id, data: s.Create, db: Database, request: Request, actor: int = edit
) -> s.Created:
    return service.create(db, actor, request, id, data)


@router.patch("/settlements/{id}")
def save(
    id: Id, data: s.Save, db: Database, request: Request, actor: int = edit
) -> s.Saved:
    return service.save(db, actor, request, id, data)


@router.post("/settlements/{id}/confirm")
def confirm_settlement(
    id: Id, data: s.Confirm, db: Database, request: Request, actor: int = confirm
) -> s.Action:
    return service.confirm(db, actor, request, id, data)


@router.post("/settlements/{id}/correct")
def correct_settlement(
    id: Id, data: s.Correct, db: Database, request: Request, actor: int = correct
) -> s.Action:
    return service.correct(db, actor, request, id, data)
