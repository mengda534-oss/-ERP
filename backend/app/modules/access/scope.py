"""Apply the requested action's scopes before counting or selecting rows."""

from dataclasses import dataclass

from fastapi import HTTPException
from sqlalchemy import Select, false, or_, true
from sqlalchemy.sql.elements import ColumnElement

from .service import grants


@dataclass
class Relations:
    # 业务模块提供基于当前账号的 SQL 条件，如相关 EXISTS 子查询。
    own: ColumnElement | None = None
    department: ColumnElement | None = None
    direct: ColumnElement | None = None
    indirect: ColumnElement | None = None
    lead: ColumnElement | None = None
    member: ColumnElement | None = None


def scoped(
    db, actor: int, query: Select, capability: str, relations: Relations
) -> Select:
    scopes = grants(db, actor).require(capability)
    candidates = {
        "self": [relations.own],
        "team": [
            relations.own,
            relations.department,
            relations.direct,
            relations.indirect,
        ],
        "direct": [relations.direct],
        "lead": [relations.lead],
        "member": [relations.member, relations.lead],
        "company": [true()],
    }
    conditions = [
        condition
        for scope in scopes
        for condition in candidates[scope]
        if condition is not None
    ]
    return query.where(or_(false(), *conditions))


def detail(db, query: Select):
    row = db.execute(query).one_or_none()
    if row is None:
        raise HTTPException(404, "记录不可用。")
    return row


def approval(db, actor: int, query: Select, relations: Relations):
    row = detail(
        db, scoped(db, actor, query, "approval.review", relations).with_for_update()
    )
    if row.applicant_id == actor:
        raise HTTPException(403, "不能审批本人的申请。")
    return row
