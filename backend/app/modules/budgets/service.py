from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.access.service import audit, grants
from app.modules.customers.service import accessible
from app.modules.customers.service import contracts as contract_table
from app.modules.projects.service import employee, project_query
from app.modules.projects.service import projects as project_table

from . import schemas as s

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def month_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def period_months(project) -> list[tuple[int, int]]:
    year, month = project.starts_on.year, project.starts_on.month
    end = (project.ends_on.year, project.ends_on.month)
    result = []
    while (year, month) <= end:
        result.append((year, month))
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return result


def valid_months(project, year: int) -> list[int]:
    return sorted(month for y, month in period_months(project) if y == year)


def allocate(total: Decimal, months: list[int]) -> dict[int, Decimal]:
    """以整数分均摊，余分按最早有效月依次分配。"""
    ordered = sorted(set(months))
    if not ordered:
        raise HTTPException(422, "没有可分摊的有效月份。")
    cents_total = int((Decimal(total) * 100).to_integral_exact())
    quotient, remainder = divmod(cents_total, len(ordered))
    return {
        month: (Decimal(quotient + (1 if index < remainder else 0)) / 100).quantize(
            CENT
        )
        for index, month in enumerate(ordered)
    }


def margin_value(gross: Decimal, revenue: Decimal) -> Decimal | None:
    if revenue == 0:
        return None
    return (gross * 100 / revenue).quantize(CENT, rounding=ROUND_HALF_UP)


def threshold_points(threshold: Decimal) -> int:
    return int((threshold * 100).to_integral_value(rounding=ROUND_HALF_UP))


def low_margin(gross: Decimal, revenue: Decimal, threshold: Decimal) -> bool:
    if revenue <= 0:
        return False
    gross_cents = int(gross * 100)
    revenue_cents = int(revenue * 100)
    return gross_cents * 10000 < revenue_cents * threshold_points(threshold)


def find_version(db, version_id: int):
    row = (
        db.execute(
            text("SELECT * FROM budget_versions WHERE id=:id"), {"id": version_id}
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "预算版本不可用。")
    return row


def load_project(db, actor: int, project_id: int, capability: str, lock=False):
    if lock:
        db.execute(
            text("SELECT id FROM projects WHERE id=:id FOR UPDATE"),
            {"id": project_id},
        )
    row = db.execute(
        project_query(db, actor, capability).where(project_table.c.id == project_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "记录不可用。")
    return row


def can(db, actor: int, project, capability: str) -> bool:
    scopes = grants(db, actor).scopes.get(capability, set())
    if not scopes:
        return False
    if "company" in scopes:
        return True
    me = employee(db, actor)
    if me is None:
        return False
    if project.lead_id == me and scopes & {"lead", "member"}:
        return True
    if "member" in scopes:
        return bool(
            db.scalar(
                text(
                    "SELECT EXISTS(SELECT 1 FROM project_members "
                    "WHERE project_id=:project AND employee_id=:employee)"
                ),
                {"project": project.id, "employee": me},
            )
        )
    return False


def project_view(db, actor: int, row) -> s.ProjectView:
    permissions = grants(db, actor)
    contract = None
    if "customers.manage" in permissions.capabilities:
        deal = (
            db.execute(
                accessible(db, actor, contract_table).where(
                    contract_table.c.id == row.contract_id
                )
            )
            .mappings()
            .one_or_none()
        )
        if deal:
            contract = s.ContractView.model_validate(dict(deal))
    currency = db.scalar(
        text("SELECT currency FROM contracts WHERE id=:id"), {"id": row.contract_id}
    )
    return s.ProjectView(
        id=row.id,
        number=row.number,
        name=row.name,
        customer=row.customer,
        contract_id=row.contract_id,
        contract_number=row.contract_number,
        contract_revision=row.contract_revision,
        currency=currency,
        lead_id=row.lead_id,
        lead=row.lead,
        kind=row.kind,
        starts_on=row.starts_on,
        ends_on=row.ends_on,
        hours=row.hours,
        threshold=row.threshold,
        status=row.status,
        contract=contract,
        can_edit=can(db, actor, row, "budget.edit"),
        can_confirm=can(db, actor, row, "budget.confirm"),
        comparison_status="待确认",
        comparison_message="Q01 含税或未税口径尚未由业务与财务共同签认，合同差额待确认。",
        income_basis="预算收入（计划）。Q02 实际收入依据尚未签认，不在预算中确认实际收入。",
        approval_basis="按现有能力矩阵由项目经理（budget.confirm）确认；Q03 领导审批路径尚未签认。",
    )


def version_summaries(db, project_id: int, open_months: list[str]):
    rows = (
        db.execute(
            text("""SELECT v.*,a.username AS actor,
            COALESCE((SELECT sum(l.amount) FROM budget_lines l
                JOIN cost_categories c ON c.code=l.category_code
                WHERE l.version_id=v.id AND c.category='收入'),0) AS total_revenue,
            COALESCE((SELECT sum(l.amount) FROM budget_lines l
                JOIN cost_categories c ON c.code=l.category_code
                WHERE l.version_id=v.id AND c.category='成本'),0) AS total_cost
            FROM budget_versions v JOIN accounts a ON a.id=v.actor_id
            WHERE v.project_id=:project ORDER BY v.version_no DESC"""),
            {"project": project_id},
        )
        .mappings()
        .all()
    )
    result = []
    for row in rows:
        values = dict(row)
        revenue = Decimal(values["total_revenue"])
        cost = Decimal(values["total_cost"])
        values.update(
            label=f"V{values['version_no']}",
            gross=revenue - cost,
            open_months=open_months,
        )
        result.append(s.VersionSummary.model_validate(values))
    return result


def fetch_lines(db, version_id: int) -> list[s.Line]:
    rows = (
        db.execute(
            text("""SELECT l.year,l.month,l.category_code,l.attribution,l.amount
            FROM budget_lines l JOIN cost_categories c ON c.code=l.category_code
            WHERE l.version_id=:id
            ORDER BY l.year,l.month,c.sort_order,
                CASE l.attribution WHEN '软件' THEN 1 WHEN '硬件' THEN 2 ELSE 3 END"""),
            {"id": version_id},
        )
        .mappings()
        .all()
    )
    return [s.Line.model_validate(dict(row)) for row in rows]


def baseline_views(
    db, project_id: int, active_version_id: int | None
) -> list[s.Baseline]:
    rows = (
        db.execute(
            text("""SELECT b.*,a.username AS actor,v.version_no,v.threshold
            FROM monthly_baselines b JOIN accounts a ON a.id=b.actor_id
            JOIN budget_versions v ON v.id=b.version_id
            WHERE b.project_id=:project ORDER BY b.year,b.month"""),
            {"project": project_id},
        )
        .mappings()
        .all()
    )
    result = []
    for row in rows:
        values = dict(row)
        values.update(
            margin=margin_value(row["gross"], row["revenue"]),
            low_margin=low_margin(row["gross"], row["revenue"], row["threshold"]),
            zero_income_with_cost=row["revenue"] == 0 and row["cost"] > 0,
            current=row["version_id"] == active_version_id,
        )
        result.append(s.Baseline.model_validate(values))
    return result


def workspace(db, actor: int, project_id: int, version_id: int | None = None):
    row = load_project(db, actor, project_id, "margin.read")
    months = period_months(row)
    baseline_rows = db.execute(
        text("SELECT year,month FROM monthly_baselines WHERE project_id=:project"),
        {"project": project_id},
    ).all()
    locked = {(year, month) for year, month in baseline_rows}
    open_months = [month_key(y, m) for y, m in months if (y, m) not in locked]
    versions = version_summaries(db, project_id, open_months)
    active = versions[0] if versions else None
    chosen = None
    if version_id is not None:
        chosen = next((v for v in versions if v.id == version_id), None)
        if chosen is None:
            raise HTTPException(404, "预算版本不可用。")
    elif active:
        chosen = active
    detail_version = None
    if chosen:
        detail_version = s.VersionDetail(
            **chosen.model_dump(), lines=fetch_lines(db, chosen.id)
        )
    categories = [
        s.Category.model_validate(dict(item))
        for item in db.execute(
            text(
                "SELECT code,name,category,sort_order FROM cost_categories "
                "WHERE enabled ORDER BY sort_order"
            )
        )
        .mappings()
        .all()
    ]
    return s.Workspace(
        project=project_view(db, actor, row),
        categories=categories,
        versions=versions,
        version=detail_version,
        baselines=baseline_views(db, project_id, active.id if active else None),
        active_version_id=active.id if active else None,
    )


def resolve_changes(
    db, project, lines: list[s.LineInput], allocations: list[s.Allocation]
):
    valid = set(period_months(project))
    locked = {
        (year, month)
        for year, month in db.execute(
            text("SELECT year,month FROM monthly_baselines WHERE project_id=:project"),
            {"project": project.id},
        ).all()
    }
    categories = set(
        db.scalars(
            text("SELECT code FROM cost_categories WHERE enabled ORDER BY sort_order")
        )
    )
    changes: dict[tuple[int, int, str, str], Decimal] = {}

    def check(year: int, month: int, code: str, label: str) -> None:
        if (year, month) not in valid:
            raise HTTPException(422, f"{label}：{year} 年 {month} 月不在项目周期内。")
        if code not in categories:
            raise HTTPException(422, f"{label}：预算科目无效。")
        if (year, month) in locked:
            raise HTTPException(
                409, f"{label}：{year} 年 {month} 月已确认，不能修改或覆盖。"
            )

    for index, line in enumerate(lines, start=1):
        label = f"第 {index} 行"
        check(line.year, line.month, line.category_code, label)
        key = (line.year, line.month, line.category_code, line.attribution)
        changes[key] = line.amount
    for index, item in enumerate(allocations, start=1):
        label = f"第 {index} 项均摊"
        if item.category_code not in categories:
            raise HTTPException(422, f"{label}：预算科目无效。")
        months = valid_months(project, item.year)
        if not months:
            raise HTTPException(422, f"{label}：{item.year} 年不在项目周期内。")
        selected = sorted(item.months) if item.months is not None else months
        if not selected:
            raise HTTPException(422, f"{label}：没有可分摊的有效月份。")
        for month in selected:
            check(item.year, month, item.category_code, label)
        for month, amount in allocate(item.total, selected).items():
            changes[(item.year, month, item.category_code, item.attribution)] = amount
    return changes


def apply_changes(db, version_id: int, changes):
    if not changes:
        return
    params = [
        {
            "version": version_id,
            "year": year,
            "month": month,
            "code": code,
            "attribution": attribution,
            "amount": amount,
        }
        for (year, month, code, attribution), amount in changes.items()
    ]
    db.execute(
        text("""INSERT INTO budget_lines
            (version_id,year,month,category_code,attribution,amount)
            VALUES (:version,:year,:month,:code,:attribution,:amount)
            ON CONFLICT(version_id,year,month,category_code,attribution)
            DO UPDATE SET amount=EXCLUDED.amount"""),
        params,
    )


def line_map(db, version_id: int) -> dict[tuple[int, int, str, str], Decimal]:
    rows = db.execute(
        text(
            "SELECT year,month,category_code,attribution,amount "
            "FROM budget_lines WHERE version_id=:id"
        ),
        {"id": version_id},
    ).all()
    return {
        (row.year, row.month, row.category_code, row.attribution): row.amount
        for row in rows
    }


def recompute_adjustment(db, version_id: int):
    version = find_version(db, version_id)
    if version["kind"] != "调整" or not version["base_version_id"]:
        return
    project = db.execute(
        text("SELECT id,starts_on,ends_on FROM projects WHERE id=:id"),
        {"id": version["project_id"]},
    ).one()
    open_months = {
        month_key(y, m)
        for y, m in period_months(project)
        if not db.scalar(
            text(
                "SELECT EXISTS(SELECT 1 FROM monthly_baselines "
                "WHERE project_id=:project AND year=:year AND month=:month)"
            ),
            {"project": project.id, "year": y, "month": m},
        )
    }
    before = line_map(db, version["base_version_id"])
    after = line_map(db, version_id)
    categories = dict(
        db.execute(text("SELECT code,category FROM cost_categories")).all()
    )
    affected = sorted(
        {
            month_key(key[0], key[1])
            for key in set(before) | set(after)
            if month_key(key[0], key[1]) in open_months
            and before.get(key, ZERO) != after.get(key, ZERO)
        }
    )
    revenue = ZERO
    cost = ZERO
    before_revenue = ZERO
    before_cost = ZERO
    for key, amount in after.items():
        if month_key(key[0], key[1]) not in affected:
            continue
        if categories.get(key[2]) == "收入":
            revenue += amount
        else:
            cost += amount
    for key, amount in before.items():
        if month_key(key[0], key[1]) not in affected:
            continue
        if categories.get(key[2]) == "收入":
            before_revenue += amount
        else:
            before_cost += amount
    db.execute(
        text("""UPDATE budget_versions SET affected_months=:months,
            before_revenue=:before_revenue,after_revenue=:after_revenue,
            before_cost=:before_cost,after_cost=:after_cost WHERE id=:id"""),
        {
            "id": version_id,
            "months": affected,
            "before_revenue": before_revenue,
            "after_revenue": revenue,
            "before_cost": before_cost,
            "after_cost": cost,
        },
    )


def totals(db, version_id: int):
    rows = db.execute(
        text("""SELECT c.category,COALESCE(sum(l.amount),0) AS amount
        FROM cost_categories c LEFT JOIN budget_lines l
            ON l.category_code=c.code AND l.version_id=:id
        GROUP BY c.category"""),
        {"id": version_id},
    ).all()
    result = {"收入": ZERO, "成本": ZERO}
    for row in rows:
        result[row.category] = row.amount
    return result["收入"], result["成本"]


def contract_currency(db, project) -> str:
    currency = db.scalar(
        text(
            "SELECT snapshot->>'currency' FROM contract_revisions "
            "WHERE contract_id=:contract AND revision=:revision"
        ),
        {"contract": project.contract_id, "revision": project.contract_revision},
    )
    if currency:
        return currency
    return db.scalar(
        text("SELECT currency FROM contracts WHERE id=:id"),
        {"id": project.contract_id},
    )


def record_budget_audit(
    db,
    *,
    actor: int,
    request,
    action: str,
    revision: int,
    reason: str,
    target_id: int,
    before: dict,
    after: dict,
):
    audit(
        db,
        actor=actor,
        request_id=request.state.request_id,
        action=action,
        target_type="budget_versions",
        target_id=str(target_id),
        revision=revision,
        reason=reason,
        before=before,
        after=after,
    )


def create(db, actor: int, request, project_id: int, data: s.Create) -> s.Created:
    project = load_project(db, actor, project_id, "budget.edit", lock=True)
    fingerprint = digest(f"{project_id}:{data.model_dump_json()}")
    existing = (
        db.execute(
            text(
                "SELECT * FROM budget_versions WHERE creator_id=:creator "
                "AND submission=:submission"
            ),
            {"creator": actor, "submission": data.submission},
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if existing["submission_fingerprint"] != fingerprint:
            raise HTTPException(409, "提交编号已用于其他预算请求，请核对原预算。")
        return s.Created(
            id=existing["id"],
            budget_id=existing["budget_id"],
            project_id=existing["project_id"],
            version_no=existing["version_no"],
            revision=existing["revision"],
            status=existing["status"],
            idempotent=True,
        )
    versions = (
        db.execute(
            text(
                "SELECT * FROM budget_versions WHERE project_id=:project "
                "ORDER BY version_no DESC"
            ),
            {"project": project_id},
        )
        .mappings()
        .all()
    )
    budget_id = db.scalar(
        text("SELECT id FROM project_budgets WHERE project_id=:project"),
        {"project": project_id},
    )
    base = None
    reason = "初始预算"
    if data.kind == "初始":
        if versions:
            raise HTTPException(409, "项目已有预算版本，请调整或直接编辑最新草稿。")
        if data.base_version_id is not None:
            raise HTTPException(422, "初始预算不能指定基础版本。")
        if not budget_id:
            budget_id = db.scalar(
                text(
                    "INSERT INTO project_budgets(project_id,created_by) "
                    "VALUES (:project,:actor) RETURNING id"
                ),
                {"project": project_id, "actor": actor},
            )
        version_no = 1
    else:
        if not versions:
            raise HTTPException(409, "请先创建初始预算。")
        if not data.reason.strip():
            raise HTTPException(422, {"reason": "调整预算须填写调整原因。"})
        base = versions[0]
        if data.base_version_id is not None and data.base_version_id != base["id"]:
            raise HTTPException(409, "请以最新预算版本为基础发起调整。")
        if base["status"] == "草稿":
            raise HTTPException(409, "最新预算仍为草稿，请直接编辑草稿。")
        open_months = [
            (year, month)
            for year, month in period_months(project)
            if not db.scalar(
                text(
                    "SELECT EXISTS(SELECT 1 FROM monthly_baselines "
                    "WHERE project_id=:project AND year=:year AND month=:month)"
                ),
                {"project": project_id, "year": year, "month": month},
            )
        ]
        if not open_months:
            raise HTTPException(409, "项目周期内所有月份已确认，没有可调整的开放月份。")
        version_no = base["version_no"] + 1
        reason = data.reason.strip()
    changes = resolve_changes(db, project, data.lines, data.allocations)
    new_id = db.scalar(
        text("""INSERT INTO budget_versions
        (budget_id,project_id,version_no,kind,status,revision,reason,base_version_id,
         actor_id,creator_id,submission,submission_fingerprint,contract_id,contract_revision,
         currency,threshold,affected_months,before_revenue,after_revenue,before_cost,after_cost)
        VALUES (:budget,:project,:version_no,:kind,'草稿',1,:reason,:base,
                :actor,:actor,:submission,:fingerprint,:contract,:contract_revision,
                :currency,:threshold,:months,0,0,0,0) RETURNING id"""),
        {
            "budget": budget_id,
            "project": project_id,
            "version_no": version_no,
            "kind": data.kind,
            "reason": reason,
            "base": base["id"] if base else None,
            "actor": actor,
            "submission": data.submission,
            "fingerprint": fingerprint,
            "contract": project.contract_id,
            "contract_revision": project.contract_revision,
            "currency": contract_currency(db, project),
            "threshold": project.threshold,
            "months": [] if base else None,
        },
    )
    if base:
        db.execute(
            text("""INSERT INTO budget_lines
            (version_id,year,month,category_code,attribution,amount)
            SELECT :new,year,month,category_code,attribution,amount
            FROM budget_lines WHERE version_id=:base"""),
            {"new": new_id, "base": base["id"]},
        )
    apply_changes(db, new_id, changes)
    if base:
        recompute_adjustment(db, new_id)
        db.execute(
            text("UPDATE budget_versions SET status='历史' WHERE id=:id"),
            {"id": base["id"]},
        )
    revenue, cost = totals(db, new_id)
    after = {
        "version_id": new_id,
        "version_no": version_no,
        "status": "草稿",
        "kind": data.kind,
        "total_revenue": str(revenue),
        "before_revenue": str(revenue),
        "after_revenue": str(revenue),
        "before_cost": str(cost),
        "after_cost": str(cost),
        "affected_months": ",".join(find_version(db, new_id)["affected_months"] or []),
        "contract_revision": project.contract_revision,
        "currency": contract_currency(db, project),
        "threshold": str(project.threshold),
    }
    before = {}
    if base:
        revenue_before, cost_before = totals(db, base["id"])
        before = {
            "version_id": base["id"],
            "version_no": base["version_no"],
            "total_revenue": str(revenue_before),
            "before_cost": str(cost_before),
        }
    record_budget_audit(
        db,
        actor=actor,
        request=request,
        action="budget.adjust" if base else "budget.create",
        revision=1,
        reason="预算调整" if base else "预算编制",
        target_id=new_id,
        before=before,
        after=after,
    )
    db.commit()
    return s.Created(
        id=new_id,
        budget_id=budget_id,
        project_id=project_id,
        version_no=version_no,
        revision=1,
        status="草稿",
    )


def saved_result(row, forked: bool, idempotent: bool = False) -> s.Saved:
    return s.Saved(
        id=row["id"],
        budget_id=row["budget_id"],
        project_id=row["project_id"],
        version_no=row["version_no"],
        revision=row["revision"],
        status=row["status"],
        forked=forked,
        idempotent=idempotent,
    )


def save(db, actor: int, request, version_id: int, data: s.Save) -> s.Saved:
    initial = find_version(db, version_id)
    project_id = initial["project_id"]
    project = load_project(db, actor, project_id, "budget.edit", lock=True)
    version = (
        db.execute(
            text("SELECT * FROM budget_versions WHERE id=:id FOR UPDATE"),
            {"id": version_id},
        )
        .mappings()
        .one()
    )
    fingerprint = digest(f"{version_id}:{data.model_dump_json()}")
    existing = (
        db.execute(
            text("""SELECT * FROM budget_versions WHERE last_save_key=:key
            AND (id=:version OR fork_from_id=:version)"""),
            {"key": data.idempotency_key, "version": version_id},
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if existing["last_save_fingerprint"] != fingerprint:
            raise HTTPException(409, "幂等键已用于其他保存请求，请刷新后重试。")
        return saved_result(existing, existing["id"] != version_id, True)
    if version["revision"] != data.revision:
        raise HTTPException(409, "预算已变更，请刷新后重试。")
    if version["status"] == "历史":
        raise HTTPException(409, "历史版本只读。")
    active_id = db.scalar(
        text(
            "SELECT id FROM budget_versions WHERE project_id=:project "
            "ORDER BY version_no DESC LIMIT 1"
        ),
        {"project": project_id},
    )
    if active_id != version_id:
        raise HTTPException(409, "仅最新版本可编辑或确认，请刷新。")
    changes = resolve_changes(db, project, data.lines, data.allocations)
    old_map = line_map(db, version_id)
    changes = {
        key: amount
        for key, amount in changes.items()
        if old_map.get(key, ZERO) != amount
    }
    if not changes:
        return saved_result(version, False, False)
    has_baseline = db.scalar(
        text("SELECT EXISTS(SELECT 1 FROM monthly_baselines WHERE version_id=:id)"),
        {"id": version_id},
    )
    if has_baseline:
        new_no = version["version_no"] + 1
        new_id = db.scalar(
            text("""INSERT INTO budget_versions
            (budget_id,project_id,version_no,kind,status,revision,reason,base_version_id,
             fork_from_id,actor_id,creator_id,submission,submission_fingerprint,contract_id,
             contract_revision,currency,threshold,affected_months,before_revenue,
             after_revenue,before_cost,after_cost,last_save_key,last_save_fingerprint)
            VALUES (:budget,:project,:number,'调整','草稿',1,:reason,:base,
                    :base,:actor,:actor,:submission,:submission_fingerprint,:contract,
                    :contract_revision,:currency,:threshold,:months,0,0,0,0,
                    :key,:fingerprint) RETURNING id"""),
            {
                "budget": version["budget_id"],
                "project": project_id,
                "number": new_no,
                "reason": data.reason.strip() or "调整已确认预算",
                "base": version_id,
                "actor": actor,
                "submission": uuid4(),
                "submission_fingerprint": digest(f"fork:{version_id}:{uuid4()}"),
                "contract": version["contract_id"],
                "contract_revision": version["contract_revision"],
                "currency": version["currency"],
                "threshold": version["threshold"],
                "months": [],
                "key": data.idempotency_key,
                "fingerprint": fingerprint,
            },
        )
        db.execute(
            text("""INSERT INTO budget_lines
            (version_id,year,month,category_code,attribution,amount)
            SELECT :new,year,month,category_code,attribution,amount
            FROM budget_lines WHERE version_id=:base"""),
            {"new": new_id, "base": version_id},
        )
        apply_changes(db, new_id, changes)
        recompute_adjustment(db, new_id)
        db.execute(
            text("UPDATE budget_versions SET status='历史' WHERE id=:id"),
            {"id": version_id},
        )
        new_version = find_version(db, new_id)
        revenue_before, cost_before = totals(db, version_id)
        revenue_after, cost_after = totals(db, new_id)
        record_budget_audit(
            db,
            actor=actor,
            request=request,
            action="budget.adjust",
            revision=1,
            reason="预算调整",
            target_id=new_id,
            before={
                "version_id": version_id,
                "version_no": version["version_no"],
                "total_revenue": str(revenue_before),
                "before_cost": str(cost_before),
            },
            after={
                "version_id": new_id,
                "version_no": new_no,
                "status": "草稿",
                "kind": "调整",
                "total_revenue": str(revenue_after),
                "before_revenue": str(new_version["before_revenue"]),
                "after_revenue": str(new_version["after_revenue"]),
                "before_cost": str(new_version["before_cost"]),
                "after_cost": str(new_version["after_cost"]),
                "affected_months": ",".join(new_version["affected_months"] or []),
            },
        )
        db.commit()
        return saved_result(new_version, True)
    apply_changes(db, version_id, changes)
    new_revision = version["revision"] + 1
    db.execute(
        text("""UPDATE budget_versions SET revision=:revision,updated_at=now(),
        reason=CASE WHEN :reason <> '' THEN :reason ELSE reason END,
        last_save_key=:key,last_save_fingerprint=:fingerprint WHERE id=:id"""),
        {
            "id": version_id,
            "revision": new_revision,
            "reason": data.reason.strip(),
            "key": data.idempotency_key,
            "fingerprint": fingerprint,
        },
    )
    if version["kind"] == "调整":
        recompute_adjustment(db, version_id)
    after_row = find_version(db, version_id)
    revenue_after, cost_after = totals(db, version_id)
    before_revenue = sum(
        (
            amount
            for key, amount in old_map.items()
            if find_category(db, key[2]) == "收入"
        ),
        ZERO,
    )
    before_cost = sum(
        (
            amount
            for key, amount in old_map.items()
            if find_category(db, key[2]) == "成本"
        ),
        ZERO,
    )
    record_budget_audit(
        db,
        actor=actor,
        request=request,
        action="budget.adjust" if version["kind"] == "调整" else "budget.save",
        revision=new_revision,
        reason="预算调整" if version["kind"] == "调整" else "预算编制",
        target_id=version_id,
        before={
            "version_id": version_id,
            "version_no": version["version_no"],
            "total_revenue": str(before_revenue),
            "before_cost": str(before_cost),
        },
        after={
            "version_id": version_id,
            "version_no": version["version_no"],
            "status": after_row["status"],
            "total_revenue": str(revenue_after),
            "after_cost": str(cost_after),
            "affected_months": ",".join(after_row["affected_months"] or []),
            "line_count": len(line_map(db, version_id)),
        },
    )
    db.commit()
    return saved_result(after_row, False)


_CATEGORY_CACHE: dict[str, str] = {}


def find_category(db, code: str) -> str:
    if code not in _CATEGORY_CACHE:
        value = db.scalar(
            text("SELECT category FROM cost_categories WHERE code=:code"),
            {"code": code},
        )
        if value is None:
            return "成本"
        _CATEGORY_CACHE[code] = value
    return _CATEGORY_CACHE[code]


def confirm(db, actor: int, request, version_id: int, data: s.Confirm) -> s.Confirmed:
    initial = find_version(db, version_id)
    project_id = initial["project_id"]
    project = load_project(db, actor, project_id, "budget.confirm", lock=True)
    version = (
        db.execute(
            text("SELECT * FROM budget_versions WHERE id=:id FOR UPDATE"),
            {"id": version_id},
        )
        .mappings()
        .one()
    )
    fingerprint = digest(f"{version_id}:{data.model_dump_json()}")
    existing = (
        db.execute(
            text("SELECT * FROM budget_confirmations WHERE idempotency_key=:key"),
            {"key": data.idempotency_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if (
            existing["fingerprint"] != fingerprint
            or existing["version_id"] != version_id
        ):
            raise HTTPException(409, "幂等键已用于其他确认请求，请刷新后重试。")
        return s.Confirmed.model_validate(existing["result"]).model_copy(
            update={"idempotent": True}
        )
    if version["revision"] != data.revision:
        raise HTTPException(409, "预算已变更，请刷新后重试。")
    latest_no = db.scalar(
        text("SELECT max(version_no) FROM budget_versions WHERE project_id=:project"),
        {"project": project_id},
    )
    if version["version_no"] != latest_no:
        raise HTTPException(409, "历史版本不能确认，请切换到最新版本。")
    months = period_months(project)
    valid = set(months)
    baselines = {
        (year, month): version_id_value
        for year, month, version_id_value in db.execute(
            text(
                "SELECT year,month,version_id FROM monthly_baselines "
                "WHERE project_id=:project"
            ),
            {"project": project_id},
        ).all()
    }
    if data.year is not None:
        if (data.year, data.month) not in valid:
            raise HTTPException(
                422, f"{data.year} 年 {data.month} 月不在项目周期内，不能确认。"
            )
        already = baselines.get((data.year, data.month))
        if already is not None and already != version_id:
            raise HTTPException(409, "该月份已按其他预算版本确认，保留原月度基准。")
        targets = [] if already == version_id else [(data.year, data.month)]
    else:
        targets = [(y, m) for y, m in months if (y, m) not in baselines]
    if not targets:
        result = s.Confirmed(
            version_id=version_id,
            version_status=version["status"],
            revision=version["revision"],
            baselines=baseline_views(db, project_id, version_id),
        )
        db.execute(
            text("""INSERT INTO budget_confirmations
            (project_id,version_id,idempotency_key,scope,year,month,revision,
             actor_id,fingerprint,result)
            VALUES (:project,:version,:key,:scope,:year,:month,:revision,
                    :actor,:fingerprint,CAST(:result AS jsonb))"""),
            {
                "project": project_id,
                "version": version_id,
                "key": data.idempotency_key,
                "scope": "月份" if data.year else "全部开放月份",
                "year": data.year,
                "month": data.month,
                "revision": version["revision"],
                "actor": actor,
                "fingerprint": fingerprint,
                "result": result.model_dump_json(),
            },
        )
        db.commit()
        return result
    lines = db.execute(
        text(
            "SELECT year,month,category_code,amount FROM budget_lines "
            "WHERE version_id=:id"
        ),
        {"id": version_id},
    ).all()
    categories = dict(
        db.execute(text("SELECT code,category FROM cost_categories")).all()
    )
    new_revision = version["revision"] + 1
    new_status = "已确认" if len(months) == len(baselines) + len(targets) else "执行中"
    created = []
    for year, month in targets:
        revenue = sum(
            (
                row.amount
                for row in lines
                if row.year == year
                and row.month == month
                and categories.get(row.category_code) == "收入"
            ),
            ZERO,
        )
        cost = sum(
            (
                row.amount
                for row in lines
                if row.year == year
                and row.month == month
                and categories.get(row.category_code) == "成本"
            ),
            ZERO,
        )
        gross = revenue - cost
        baseline_id = db.scalar(
            text("""INSERT INTO monthly_baselines
            (project_id,version_id,year,month,revenue,cost,gross,actor_id)
            VALUES (:project,:version,:year,:month,:revenue,:cost,:gross,:actor)
            RETURNING id"""),
            {
                "project": project_id,
                "version": version_id,
                "year": year,
                "month": month,
                "revenue": revenue,
                "cost": cost,
                "gross": gross,
                "actor": actor,
            },
        )
        created.append(
            {
                "id": baseline_id,
                "year": year,
                "month": month,
                "revenue": str(revenue),
                "cost": str(cost),
                "gross": str(gross),
                "version_id": version_id,
                "version_no": version["version_no"],
                "threshold": str(version["threshold"]),
            }
        )
    db.execute(
        text("""UPDATE budget_versions SET revision=:revision,status=:status,
        confirmed_at=COALESCE(confirmed_at,now()),updated_at=now() WHERE id=:id"""),
        {"id": version_id, "revision": new_revision, "status": new_status},
    )
    db.execute(
        text("UPDATE projects SET status='执行中' WHERE id=:id AND status='待编预算'"),
        {"id": project_id},
    )
    for item in created:
        audit(
            db,
            actor=actor,
            request_id=request.state.request_id,
            action="budget.confirm",
            target_type="monthly_baselines",
            target_id=str(item["id"]),
            revision=new_revision,
            reason="预算确认",
            before={},
            after=item,
        )
    result = s.Confirmed(
        version_id=version_id,
        version_status=new_status,
        revision=new_revision,
        baselines=baseline_views(db, project_id, version_id),
    )
    db.execute(
        text("""INSERT INTO budget_confirmations
        (project_id,version_id,idempotency_key,scope,year,month,revision,
         actor_id,fingerprint,result)
        VALUES (:project,:version,:key,:scope,:year,:month,:revision,
                :actor,:fingerprint,CAST(:result AS jsonb))"""),
        {
            "project": project_id,
            "version": version_id,
            "key": data.idempotency_key,
            "scope": "月份" if data.year else "全部开放月份",
            "year": data.year,
            "month": data.month,
            "revision": new_revision,
            "actor": actor,
            "fingerprint": fingerprint,
            "result": result.model_dump_json(),
        },
    )
    db.commit()
    return result
