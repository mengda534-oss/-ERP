from datetime import timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import column, select, table, text, update

from app.core.numbering import allocate
from app.modules.access.scope import Relations, detail, scoped
from app.modules.access.service import check_revision, grants
from app.modules.customers.service import (
    accessible,
    contracts,
    customers,
    get_row,
    staff,
)
from app.modules.people.service import record, visible

from . import schemas as s

projects = table(
    "projects",
    *(
        column(key)
        for key in s.Summary.model_fields
        if key not in ("customer", "contract_number", "lead")
    ),
)
members = table("project_members", column("project_id"), column("employee_id"))


def employee(db, actor):
    return db.scalar(
        text("SELECT id FROM employees WHERE account_id=:actor"), {"actor": actor}
    )


def project_query(db, actor, capability="project.read"):
    me = employee(db, actor)
    relations = Relations(
        lead=projects.c.lead_id == me,
        member=projects.c.id.in_(
            select(members.c.project_id).where(members.c.employee_id == me)
        ),
    )
    query = select(
        projects,
        customers.c.name.label("customer"),
        contracts.c.number.label("contract_number"),
        staff.c.name.label("lead"),
    ).select_from(
        projects.join(customers, projects.c.customer_id == customers.c.id)
        .join(contracts, projects.c.contract_id == contracts.c.id)
        .join(staff, projects.c.lead_id == staff.c.id)
    )
    return scoped(db, actor, query, capability, relations)


def allowed(db, actor, lead_id, capability):
    scopes = grants(db, actor).scopes.get(capability, set())
    return "company" in scopes or ("lead" in scopes and employee(db, actor) == lead_id)


def candidates(db, actor):
    # Cross-department invitations expose only name and number. Leads must be in personnel scope.
    team = set(db.scalars(select(visible(db, actor).subquery().c.id)))
    me = employee(db, actor)
    scopes = grants(db, actor).scopes.get("threshold.edit", set())
    rows = db.execute(
        text("""
        WITH assigned AS (
            SELECT account_id,role FROM account_roles UNION
            SELECT e.account_id,p.role FROM employees e JOIN positions p ON p.id=e.position_id
        )
        SELECT e.id,e.number,e.name,
            bool_or(c.capability='project.edit') AND bool_or(c.capability='project.read') AS lead,
            bool_or(c.capability='project.read' AND c.scope IN ('member','company')) AS member
        FROM employees e JOIN accounts a ON e.account_id=a.id AND a.enabled
        JOIN assigned r ON r.account_id=a.id JOIN role_capabilities c ON c.role=r.role AND c.enabled
        GROUP BY e.id ORDER BY regexp_replace(e.number,'[0-9]+$',''),substring(e.number,'[0-9]+$')::numeric NULLS FIRST,e.number
    """)
    )
    return [
        s.Candidate(
            id=r.id,
            name=r.name,
            number=r.number,
            lead=r.lead and r.id in team,
            member=r.member,
            self_account=r.id == me,
            can_threshold="company" in scopes or ("lead" in scopes and r.id == me),
        )
        for r in rows
        if r.member or (r.lead and r.id in team)
    ]


def validate_team(db, actor, lead, ids, check_lead=True):
    choices = candidates(db, actor)
    if check_lead and lead not in {r.id for r in choices if r.lead}:
        raise HTTPException(422, "请选择范围内有项目查看和维护权限的在职经理。")
    if lead in ids or len(set(ids)) != len(ids):
        raise HTTPException(422, "成员重复或与项目经理重复。")
    if not set(ids) <= {r.id for r in choices if r.member}:
        raise HTTPException(422, "成员需要启用账号和参与项目的查看权限。")


def snapshot(db, id):
    params = {"id": id}

    def rows(sql):
        return db.execute(text(sql), params).mappings().all()

    project = (
        db.execute(
            text("""SELECT p.*,c.name customer,k.number contract_number,e.name lead
        FROM projects p JOIN customers c ON c.id=p.customer_id JOIN contracts k ON k.id=p.contract_id
        JOIN employees e ON e.id=p.lead_id WHERE p.id=:id"""),
            params,
        )
        .mappings()
        .one()
    )
    return s.Snapshot(
        **project,
        members=rows(
            "SELECT e.id,e.name,e.number FROM project_members m JOIN employees e ON e.id=m.employee_id WHERE project_id=:id ORDER BY e.id"
        ),
        stages=rows(
            "SELECT s.*,e.name owner FROM project_stages s JOIN employees e ON e.id=s.owner_id WHERE project_id=:id ORDER BY s.id"
        ),
        milestones=rows(
            "SELECT m.*,e.name owner FROM milestones m JOIN employees e ON e.id=m.owner_id JOIN project_stages s ON s.id=m.stage_id WHERE project_id=:id ORDER BY m.id"
        ),
    )


def locked(db, actor, id, change=None):
    # Recheck membership after waiting for a concurrent handover or removal.
    if change is None:
        db.execute(text("SELECT id FROM projects WHERE id=:id FOR SHARE"), {"id": id})
    else:
        db.execute(text("SELECT id FROM projects WHERE id=:id FOR UPDATE"), {"id": id})
    row = detail(db, project_query(db, actor).where(projects.c.id == id))
    if change:
        check_revision(row.revision, change)
    return snapshot(db, id)


def overview(db, actor, id):
    item = locked(db, actor, id)
    contract = None
    if "customers.manage" in grants(db, actor).capabilities:
        contract = (
            db.execute(
                accessible(db, actor, contracts).where(
                    contracts.c.id == item.contract_id
                )
            )
            .mappings()
            .one_or_none()
        )
    history = (
        db.execute(
            text("""SELECT h.*,t.transferred,t.keep_previous FROM project_history h
        LEFT JOIN handovers t USING(project_id,revision) WHERE project_id=:id ORDER BY revision DESC"""),
            {"id": id},
        )
        .mappings()
        .all()
    )
    return s.Project(
        **item.model_dump(),
        history=history,
        contract=contract,
        employee_id=employee(db, actor),
        can_edit=allowed(db, actor, item.lead_id, "project.edit"),
        can_threshold=allowed(db, actor, item.lead_id, "threshold.edit"),
    )


def set_members(db, id, ids):
    db.execute(text("DELETE FROM project_members WHERE project_id=:id"), {"id": id})
    if ids:
        db.execute(
            text("INSERT INTO project_members VALUES (:id,:person)"),
            [{"id": id, "person": person} for person in ids],
        )


def validate_plan(item):
    if item.starts_on > item.ends_on:
        raise HTTPException(422, "项目开始日期不能晚于结束日期。")
    active = {item.lead_id, *(m.id for m in item.members)}
    for task in item.stages + item.milestones:
        if not task.done and task.owner_id not in active:
            raise HTTPException(422, "请先移交未完成事项，负责人须在项目团队内。")
    for stage in item.stages:
        if not item.starts_on <= stage.starts_on <= stage.ends_on <= item.ends_on:
            raise HTTPException(422, "阶段日期须在项目周期内。")
        for task in item.milestones:
            if task.stage_id != stage.id:
                continue
            if not stage.starts_on <= task.due_on <= stage.ends_on:
                raise HTTPException(422, "里程碑须在所属阶段内。")
            if stage.done and not task.done:
                raise HTTPException(422, "请先完成阶段中的里程碑。")


def finish(db, actor, request, id, reason, old=None, transfer=None):
    if old:
        db.execute(
            update(projects)
            .where(projects.c.id == id)
            .values(revision=old.revision + 1)
        )
    item = snapshot(db, id)
    validate_plan(item)
    params = {
        "id": id,
        "revision": item.revision,
        "actor": actor,
        "reason": reason,
        "snapshot": item.model_dump_json(),
    }
    db.execute(
        text("""INSERT INTO project_history(project_id,revision,actor_id,reason,snapshot)
        VALUES (:id,:revision,:actor,:reason,CAST(:snapshot AS jsonb))"""),
        params,
    )
    action, label = (
        ("project.update", "项目维护") if old else ("project.create", "项目立项")
    )
    row = item.model_dump()
    if transfer:
        action, label = "project.handover", "负责人交接"
        row["transferred"] = transfer["count"]
        db.execute(
            text(
                "INSERT INTO handovers VALUES (:id,:revision,:previous,:lead,:keep,:count)"
            ),
            params | transfer,
        )
    record(
        db,
        actor,
        request,
        "projects",
        action,
        row,
        label,
        old.model_dump() if old else None,
    )
    db.commit()
    return {"id": id, "revision": item.revision, "number": item.number}


def create(db, actor, request, data):
    deal = get_row(db, actor, contracts, data.contract_id, True)
    if deal["customer_id"] != data.customer_id:
        raise HTTPException(422, "客户与合同不匹配。")
    params = dict(
        data.model_dump(exclude={"member_ids"}),
        creator_id=actor,
        payload=data.model_dump_json(),
    )
    existing = db.execute(
        text(
            "SELECT id,number,payload FROM projects WHERE creator_id=:creator_id AND submission=:submission"
        ),
        params,
    ).first()
    if existing:
        if existing.payload != data.model_dump(mode="json"):
            raise HTTPException(409, "立项请求编号已使用，请核对原项目。")
        return {"id": existing.id, "number": existing.number, "revision": 1}
    if data.contract_revision != deal["revision"]:
        raise HTTPException(409, "合同已修订，请重新选择。")
    validate_team(db, actor, data.lead_id, data.member_ids)
    if data.threshold != Decimal(20) and not allowed(
        db, actor, data.lead_id, "threshold.edit"
    ):
        raise HTTPException(403, "缺少警戒线配置权限。")
    if data.starts_on > data.ends_on:
        raise HTTPException(422, "项目开始日期不能晚于结束日期。")
    names = db.scalar(
        text("SELECT stages FROM stage_templates WHERE id=:template_id"), params
    )
    if not names:
        raise HTTPException(422, "阶段模板不可用。")
    params["number"] = allocate(db, "projects", None)
    id = db.scalar(
        text("""INSERT INTO projects(number,name,kind,contract_id,customer_id,contract_revision,starts_on,ends_on,hours,threshold,lead_id,template_id,creator_id,submission,payload)
        VALUES(:number,:name,:kind,:contract_id,:customer_id,:contract_revision,:starts_on,:ends_on,:hours,:threshold,:lead_id,:template_id,:creator_id,:submission,CAST(:payload AS jsonb)) RETURNING id"""),
        params,
    )
    set_members(db, id, data.member_ids)
    days = (data.ends_on - data.starts_on).days + 1
    for index, name in enumerate(names):
        start = days * index // len(names)
        end = max(start, days * (index + 1) // len(names) - 1)
        db.execute(
            text(
                "INSERT INTO project_stages(project_id,name,starts_on,ends_on,owner_id) VALUES(:id,:name,:start,:end,:lead)"
            ),
            {
                "id": id,
                "name": name,
                "start": data.starts_on + timedelta(days=start),
                "end": data.starts_on + timedelta(days=end),
                "lead": data.lead_id,
            },
        )
    return finish(db, actor, request, id, "项目立项")


def save_task(db, old, task, editor, me):
    stage = isinstance(task, s.Stage)
    tasks = old.stages if stage else old.milestones
    previous = next((t for t in tasks if t.id == task.id), None)
    if task.id and not previous:
        raise HTTPException(404, "事项不可用。")
    if previous and previous.done:
        raise HTTPException(409, "已完成事项保留原记录。")
    if not editor and (
        not previous
        or previous.owner_id != me
        or not task.done
        or any(
            getattr(previous, k) != v
            for k, v in task.model_dump(exclude={"done"}).items()
        )
    ):
        raise HTTPException(403, "成员仅可完成本人事项。")
    if task.owner_id not in {old.lead_id, *(m.id for m in old.members)}:
        raise HTTPException(422, "负责人须在项目团队内。")
    if previous and task.done and task.owner_id != previous.owner_id:
        raise HTTPException(422, "请先单独变更责任人。")
    params = task.model_dump()
    if stage:
        if task.starts_on > task.ends_on:
            raise HTTPException(422, "阶段开始日期不能晚于结束日期。")
        db.execute(
            text(
                "UPDATE project_stages SET name=:name,owner_id=:owner_id,starts_on=:starts_on,ends_on=:ends_on,done=:done WHERE id=:id"
            ),
            params,
        )
    else:
        if task.stage_id not in {t.id for t in old.stages if not t.done}:
            raise HTTPException(422, "请选择本项目未完成的阶段。")
        if previous:
            db.execute(
                text(
                    "UPDATE milestones SET stage_id=:stage_id,name=:name,owner_id=:owner_id,due_on=:due_on,done=:done WHERE id=:id"
                ),
                params,
            )
        else:
            db.execute(
                text(
                    "INSERT INTO milestones(stage_id,name,owner_id,due_on,done) VALUES(:stage_id,:name,:owner_id,:due_on,:done)"
                ),
                params,
            )


def edit(db, actor, request, id, data):
    old = locked(db, actor, id, data)
    editor = allowed(db, actor, old.lead_id, "project.edit")
    changes = data.model_dump(exclude_unset=True, exclude={"revision", "reason"})
    if not changes or None in changes.values():
        raise HTTPException(422, "请填写修改内容。")
    if "threshold" in changes and not allowed(db, actor, old.lead_id, "threshold.edit"):
        raise HTTPException(403, "缺少警戒线配置权限。")
    if not editor and changes.keys() - {"threshold", "stage", "milestone"}:
        raise HTTPException(403, "缺少项目维护权限。")
    if "stage" in changes and "milestone" in changes:
        raise HTTPException(422, "请逐项保存阶段或里程碑。")
    for key in ("stage", "milestone"):
        if changes.pop(key, None):
            save_task(db, old, getattr(data, key), editor, employee(db, actor))
    ids = changes.pop("member_ids", None)
    if ids is not None:
        validate_team(db, actor, old.lead_id, ids, False)
        set_members(db, id, ids)
    if changes.get("starts_on", old.starts_on) > changes.get("ends_on", old.ends_on):
        raise HTTPException(422, "项目开始日期不能晚于结束日期。")
    if changes:
        db.execute(update(projects).where(projects.c.id == id).values(**changes))
    return finish(db, actor, request, id, data.reason, old)


def handover(db, actor, request, id, data):
    old = locked(db, actor, id, data)
    if not allowed(db, actor, old.lead_id, "project.edit"):
        raise HTTPException(403, "仅负责人可交接。")
    if old.lead_id == data.lead_id:
        raise HTTPException(422, "请选择不同的项目经理。")
    ids = {m.id for m in old.members} - {data.lead_id}
    if data.keep_previous:
        ids.add(old.lead_id)
    validate_team(db, actor, data.lead_id, list(ids))
    set_members(db, id, ids)
    params = {
        "id": id,
        "previous": old.lead_id,
        "lead": data.lead_id,
        "keep": data.keep_previous,
        "count": 0,
    }
    if not data.keep_previous:
        for sql in (
            "UPDATE project_stages SET owner_id=:lead WHERE project_id=:id AND owner_id=:previous AND NOT done",
            "UPDATE milestones SET owner_id=:lead WHERE stage_id IN (SELECT id FROM project_stages WHERE project_id=:id) AND owner_id=:previous AND NOT done",
        ):
            params["count"] += db.execute(text(sql), params).rowcount
    db.execute(text("UPDATE projects SET lead_id=:lead WHERE id=:id"), params)
    return finish(db, actor, request, id, data.reason, old, params)
