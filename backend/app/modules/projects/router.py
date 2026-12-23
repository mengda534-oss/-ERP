from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, text

from app.core.numbering import NumberedResult
from app.modules.access.router import Page, Paging, require
from app.modules.access.service import grants
from app.modules.auth.router import Database, current_account
from app.modules.auth.schemas import ApiError
from app.modules.customers.service import contracts, customers, page, staff
from app.modules.people.router import directory_reader
from app.modules.people.schemas import Id, Saved
from app.modules.people.service import execute, record

from . import schemas as s
from . import service
from .service import projects

router = APIRouter(
    prefix="/api/v1",
    tags=["项目管理"],
    dependencies=[Depends(directory_reader)],
    responses={code: {"model": ApiError} for code in (401, 403, 404, 409, 422, 503)},
)
read = require("project.read")
edit = require("project.edit")
identity = Depends(current_account)


@router.get("/stage-templates")
def templates(db: Database, account=identity) -> list[s.TemplateRow]:
    if not {"project.read", "accounts.manage"}.intersection(
        grants(db, account.id).capabilities
    ):
        raise HTTPException(403, "缺少操作权限。")
    return (
        db.execute(text("SELECT id,name,stages FROM stage_templates ORDER BY id"))
        .mappings()
        .all()
    )


@router.post("/stage-templates")
def template(
    data: s.Template,
    db: Database,
    request: Request,
    actor: int = require("accounts.manage"),
) -> Saved:
    row = execute(
        db,
        "INSERT INTO stage_templates(name,stages,actor_id) VALUES (:name,:stages,:actor) RETURNING id,1 revision",
        dict(data.model_dump(), actor=actor),
    )
    record(db, actor, request, "stage_templates", "template.create", row, "阶段模板")
    db.commit()
    return row


@router.get("/project-candidates")
def candidates(db: Database, actor: int = edit) -> list[s.Candidate]:
    return service.candidates(db, actor)


@router.get("/projects")
def listing(
    db: Database,
    paging: Paging,
    q: str = Query("", max_length=80),
    kind: str = Query("", max_length=80),
    status: str = "",
    sort: Literal["number", "start", "newest"] = "number",
    actor: int = read,
) -> Page[s.Summary]:
    query = service.project_query(db, actor)
    if q:
        query = query.where(
            or_(
                *(
                    func.strpos(func.lower(field), q.lower()) > 0
                    for field in (
                        projects.c.number,
                        projects.c.name,
                        customers.c.name,
                        contracts.c.number,
                        staff.c.name,
                    )
                )
            )
        )
    if kind:
        query = query.where(projects.c.kind == kind)
    if status:
        query = query.where(projects.c.status == status)
    if sort == "start":
        query = query.order_by(projects.c.starts_on)
    if sort == "newest":
        query = query.order_by(projects.c.id.desc())
    return page(db, query, paging)


@router.post("/projects", dependencies=[read])
def create(
    data: s.Create, db: Database, request: Request, actor: int = edit
) -> NumberedResult:
    return service.create(db, actor, request, data)


@router.get("/projects/{id}")
def project(id: Id, db: Database, actor: int = read) -> s.Project:
    return service.overview(db, actor, id)


@router.patch("/projects/{id}")
def update(
    id: Id, data: s.Edit, db: Database, request: Request, actor: int = read
) -> Saved:
    return service.edit(db, actor, request, id, data)


@router.post("/projects/{id}/handover")
def handover(
    id: Id, data: s.Transfer, db: Database, request: Request, actor: int = edit
) -> Saved:
    return service.handover(db, actor, request, id, data)
