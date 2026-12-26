import json
from decimal import Decimal
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from app.modules.access.service import audit, grants
from app.modules.budgets import service as budgets
from app.modules.projects.service import employee

from . import schemas as s

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
ATTRIBUTIONS = ("软件", "硬件", "公共")
SELECT_SETTLEMENT = """SELECT st.*,creator.username AS actor,
    confirmer.username AS confirmed_by_name,b.version_id AS budget_version_id
    FROM monthly_settlements st
    JOIN accounts creator ON creator.id=st.created_by
    LEFT JOIN accounts confirmer ON confirmer.id=st.confirmed_by
    LEFT JOIN monthly_baselines b ON b.id=st.baseline_id"""


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def label_of(version_no: int, kind: str = "") -> str:
    suffix = f" · {kind}" if kind else ""
    return f"V{version_no}{suffix}"


def margin_delta(actual: Decimal | None, budget: Decimal | None) -> Decimal | None:
    if actual is None or budget is None:
        return None
    return (actual - budget).quantize(CENT)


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
    base = budgets.project_view(db, actor, row).model_dump()
    base.update(
        can_edit=can(db, actor, row, "settlement.edit"),
        can_confirm=can(db, actor, row, "settlement.confirm"),
        can_correct=can(db, actor, row, "settlement.correct"),
    )
    return s.ProjectView.model_validate(base)


def category_rows(db) -> list[dict]:
    return [
        dict(row)
        for row in db.execute(
            text(
                "SELECT code,name,category,sort_order FROM cost_categories "
                "WHERE enabled ORDER BY sort_order"
            )
        )
        .mappings()
        .all()
    ]


def baseline_for(db, project_id: int, year: int, month: int):
    return (
        db.execute(
            text("""SELECT b.*,v.version_no,v.threshold,v.currency
            FROM monthly_baselines b JOIN budget_versions v ON v.id=b.version_id
            WHERE b.project_id=:project AND b.year=:year AND b.month=:month"""),
            {"project": project_id, "year": year, "month": month},
        )
        .mappings()
        .one_or_none()
    )


def budget_map(db, version_id: int, year: int, month: int):
    rows = db.execute(
        text(
            "SELECT category_code,attribution,amount FROM budget_lines "
            "WHERE version_id=:version AND year=:year AND month=:month"
        ),
        {"version": version_id, "year": year, "month": month},
    ).all()
    return {(row.category_code, row.attribution): row.amount for row in rows}


def find_settlement(db, settlement_id: int):
    row = (
        db.execute(
            text("SELECT * FROM monthly_settlements WHERE id=:id"),
            {"id": settlement_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "决算记录不可用。")
    return row


def validate_records(
    db, categories: dict[str, str], direction: str, records: list[s.SourceRecordInput]
):
    normalized = []
    for index, item in enumerate(records, start=1):
        actual_category = categories.get(item.category_code)
        if actual_category is None:
            raise HTTPException(422, f"第 {index} 条{direction}来源的科目无效。")
        if actual_category != direction:
            raise HTTPException(
                422, f"第 {index} 条来源的科目应属于{direction}，不能混入另一方向。"
            )
        reference = item.source_reference.strip()
        reason = item.reason.strip()
        if not reference:
            raise HTTPException(422, f"第 {index} 条{direction}来源须填写凭据标识。")
        if not reason:
            raise HTTPException(422, f"第 {index} 条{direction}来源须填写原因。")
        normalized.append(
            {
                "category_code": item.category_code,
                "attribution": item.attribution,
                "amount": Decimal(item.amount).quantize(CENT),
                "source_type": item.source_type,
                "source_line_no": index,
                "source_reference": reference,
                "reason": reason,
            }
        )
    return normalized


def validate_reasons(db, categories: dict[str, str], rows: list[s.VarianceReasonInput]):
    reasons: dict[tuple[str, str], str] = {}
    for index, item in enumerate(rows, start=1):
        if item.category_code not in categories:
            raise HTTPException(422, f"第 {index} 条差异原因的科目无效。")
        key = (item.category_code, item.attribution)
        if key in reasons:
            raise HTTPException(422, f"第 {index} 条差异原因的科目与归属重复。")
        reasons[key] = item.reason.strip()
    return reasons


def compute_state(
    db,
    project,
    year: int,
    month: int,
    income_inputs: list[s.SourceRecordInput],
    cost_inputs: list[s.SourceRecordInput],
    reason_inputs: list[s.VarianceReasonInput],
):
    categories = category_rows(db)
    direction = {row["code"]: row["category"] for row in categories}
    income = validate_records(db, direction, "收入", income_inputs)
    cost = validate_records(db, direction, "成本", cost_inputs)
    reasons = validate_reasons(db, direction, reason_inputs)
    baseline = baseline_for(db, project.id, year, month)
    bmap = budget_map(db, baseline["version_id"], year, month) if baseline else {}
    actual_income: dict[tuple[str, str], Decimal] = {}
    actual_cost: dict[tuple[str, str], Decimal] = {}
    for row in income:
        key = (row["category_code"], row["attribution"])
        actual_income[key] = actual_income.get(key, ZERO) + row["amount"]
    for row in cost:
        key = (row["category_code"], row["attribution"])
        actual_cost[key] = actual_cost.get(key, ZERO) + row["amount"]
    lines = []
    for category in categories:
        code = category["code"]
        for attribution in ATTRIBUTIONS:
            key = (code, attribution)
            budget_amount = Decimal(bmap.get(key, ZERO)).quantize(CENT)
            actual_amount = (
                actual_income.get(key, ZERO)
                if category["category"] == "收入"
                else actual_cost.get(key, ZERO)
            )
            snapshots = [
                {
                    "source_type": row["source_type"],
                    "source_line_no": row["source_line_no"],
                    "source_reference": row["source_reference"],
                    "amount": str(row["amount"]),
                    "reason": row["reason"],
                }
                for row in (income if category["category"] == "收入" else cost)
                if row["category_code"] == code and row["attribution"] == attribution
            ]
            lines.append(
                {
                    "category_code": code,
                    "category_name": category["name"],
                    "category": category["category"],
                    "attribution": attribution,
                    "budget_amount": budget_amount,
                    "actual_amount": actual_amount,
                    "variance_amount": actual_amount - budget_amount,
                    "variance_reason": reasons.get(key, ""),
                    "source_type": "人工",
                    "source_snapshot": snapshots,
                }
            )
    budget_revenue = Decimal(baseline["revenue"]).quantize(CENT) if baseline else ZERO
    budget_cost = Decimal(baseline["cost"]).quantize(CENT) if baseline else ZERO
    budget_gross = (budget_revenue - budget_cost).quantize(CENT)
    actual_revenue = sum(
        (item["actual_amount"] for item in lines if item["category"] == "收入"),
        ZERO,
    )
    actual_cost = sum(
        (item["actual_amount"] for item in lines if item["category"] == "成本"), ZERO
    )
    actual_gross = (actual_revenue - actual_cost).quantize(CENT)
    return {
        "baseline": baseline,
        "budget_version_no": baseline["version_no"] if baseline else None,
        "budget_revenue": budget_revenue,
        "budget_cost": budget_cost,
        "budget_gross": budget_gross,
        "budget_margin": (
            budgets.margin_value(budget_gross, budget_revenue) if baseline else None
        ),
        "threshold": (baseline["threshold"] if baseline else project.threshold),
        "currency": (
            baseline["currency"] if baseline else budgets.contract_currency(db, project)
        ),
        "actual_revenue": actual_revenue,
        "actual_cost": actual_cost,
        "actual_gross": actual_gross,
        "revenue_variance": actual_revenue - budget_revenue,
        "cost_variance": actual_cost - budget_cost,
        "gross_variance": actual_gross - budget_gross,
        "actual_margin": budgets.margin_value(actual_gross, actual_revenue),
        "margin_variance": margin_delta(
            budgets.margin_value(actual_gross, actual_revenue),
            budgets.margin_value(budget_gross, budget_revenue) if baseline else None,
        ),
        "income_record_count": len(income),
        "cost_record_count": len(cost),
        "lines": lines,
        "income_records": income,
        "cost_records": cost,
    }


def state_params(state: dict) -> dict:
    baseline = state["baseline"]
    return {
        "baseline_id": baseline["id"] if baseline else None,
        "budget_version_no": state["budget_version_no"],
        "budget_revenue": state["budget_revenue"],
        "budget_cost": state["budget_cost"],
        "budget_gross": state["budget_gross"],
        "budget_margin": state["budget_margin"],
        "threshold": state["threshold"],
        "currency": state["currency"],
        "actual_revenue": state["actual_revenue"],
        "actual_cost": state["actual_cost"],
        "actual_gross": state["actual_gross"],
        "revenue_variance": state["revenue_variance"],
        "cost_variance": state["cost_variance"],
        "gross_variance": state["gross_variance"],
        "actual_margin": state["actual_margin"],
        "margin_variance": state["margin_variance"],
        "income_record_count": state["income_record_count"],
        "cost_record_count": state["cost_record_count"],
    }


def insert_state(
    db, settlement_id: int, project_id: int, year: int, month: int, actor: int, state
):
    db.execute(
        text("DELETE FROM project_income_records WHERE settlement_id=:id;"),
        {"id": settlement_id},
    )
    db.execute(
        text("DELETE FROM project_cost_records WHERE settlement_id=:id;"),
        {"id": settlement_id},
    )
    db.execute(
        text("DELETE FROM settlement_lines WHERE settlement_id=:id;"),
        {"id": settlement_id},
    )
    for table, rows in (
        ("project_income_records", state["income_records"]),
        ("project_cost_records", state["cost_records"]),
    ):
        if rows:
            db.execute(
                text(f"""INSERT INTO {table}
                (settlement_id,project_id,year,month,category_code,attribution,amount,
                 source_type,source_line_no,source_reference,reason,created_by)
                VALUES (:settlement,:project,:year,:month,:category_code,:attribution,
                 :amount,:source_type,:source_line_no,:source_reference,:reason,:actor)"""),
                [
                    dict(
                        row,
                        settlement=settlement_id,
                        project=project_id,
                        year=year,
                        month=month,
                        actor=actor,
                    )
                    for row in rows
                ],
            )
    if state["lines"]:
        db.execute(
            text("""INSERT INTO settlement_lines
            (settlement_id,project_id,year,month,category_code,attribution,
             budget_amount,actual_amount,variance_amount,variance_reason,
             source_type,source_snapshot)
            VALUES (:settlement,:project,:year,:month,:category_code,:attribution,
             :budget_amount,:actual_amount,:variance_amount,:variance_reason,
             :source_type,CAST(:source_snapshot AS jsonb))"""),
            [
                {
                    **row,
                    "settlement": settlement_id,
                    "project": project_id,
                    "year": year,
                    "month": month,
                    "source_snapshot": json.dumps(
                        row["source_snapshot"], ensure_ascii=False, default=str
                    ),
                }
                for row in state["lines"]
            ],
        )


def summary_from_row(row) -> s.SettlementSummary:
    values = dict(row)
    values["label"] = label_of(row["version_no"])
    return s.SettlementSummary.model_validate(values)


def fetch_settlements(db, project_id: int) -> list[s.SettlementSummary]:
    rows = (
        db.execute(
            text(
                SELECT_SETTLEMENT + " WHERE st.project_id=:project "
                "ORDER BY st.year,st.month,st.version_no DESC"
            ),
            {"project": project_id},
        )
        .mappings()
        .all()
    )
    return [summary_from_row(row) for row in rows]


def detail(db, settlement_id: int) -> s.SettlementDetail:
    row = (
        db.execute(
            text(SELECT_SETTLEMENT + " WHERE st.id=:id"),
            {"id": settlement_id},
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        raise HTTPException(404, "决算记录不可用。")
    values = dict(row)
    values["label"] = label_of(row["version_no"])
    lines = (
        db.execute(
            text("""SELECT l.*,c.name AS category_name,c.category
            FROM settlement_lines l JOIN cost_categories c ON c.code=l.category_code
            WHERE l.settlement_id=:id
            ORDER BY c.sort_order,CASE l.attribution
                WHEN '软件' THEN 1 WHEN '硬件' THEN 2 ELSE 3 END"""),
            {"id": settlement_id},
        )
        .mappings()
        .all()
    )
    income = (
        db.execute(
            text("""SELECT id,category_code,attribution,amount,source_type,
            source_line_no,source_reference,reason FROM project_income_records
            WHERE settlement_id=:id ORDER BY source_line_no"""),
            {"id": settlement_id},
        )
        .mappings()
        .all()
    )
    cost = (
        db.execute(
            text("""SELECT id,category_code,attribution,amount,source_type,
            source_line_no,source_reference,reason FROM project_cost_records
            WHERE settlement_id=:id ORDER BY source_line_no"""),
            {"id": settlement_id},
        )
        .mappings()
        .all()
    )
    return s.SettlementDetail(
        **values,
        lines=[s.Line.model_validate(dict(item)) for item in lines],
        income_records=[s.SourceRecord.model_validate(dict(item)) for item in income],
        cost_records=[s.SourceRecord.model_validate(dict(item)) for item in cost],
    )


def workspace(
    db,
    actor: int,
    project_id: int,
    year: int | None = None,
    month: int | None = None,
    settlement_id: int | None = None,
) -> s.Workspace:
    row = budgets.load_project(db, actor, project_id, "margin.read")
    categories = [s.Category.model_validate(item) for item in category_rows(db)]
    summaries = fetch_settlements(db, project_id)
    by_month: dict[tuple[int, int], dict[str, s.SettlementSummary]] = {}
    for item in summaries:
        by_month.setdefault((item.year, item.month), {})[item.status] = item
    months = []
    for y, m in budgets.period_months(row):
        baseline = baseline_for(db, project_id, y, m)
        month_items = by_month.get((y, m), {})
        active = month_items.get("已确认")
        draft = month_items.get("草稿")
        status = "草稿" if draft else ("已确认" if active else "未决算")
        months.append(
            s.MonthOption(
                year=y,
                month=m,
                key=budgets.month_key(y, m),
                label=f"{y} 年 {m} 月",
                has_baseline=baseline is not None,
                baseline_id=baseline["id"] if baseline else None,
                baseline_version_no=baseline["version_no"] if baseline else None,
                baseline_revenue=baseline["revenue"] if baseline else None,
                baseline_cost=baseline["cost"] if baseline else None,
                baseline_gross=baseline["gross"] if baseline else None,
                baseline_margin=(
                    budgets.margin_value(baseline["gross"], baseline["revenue"])
                    if baseline
                    else None
                ),
                active_settlement_id=active.id if active else None,
                draft_settlement_id=draft.id if draft else None,
                settlement_status=status,
            )
        )
    chosen = None
    if settlement_id is not None:
        chosen = next((item for item in summaries if item.id == settlement_id), None)
        if chosen is None:
            raise HTTPException(404, "决算记录不可用。")
    elif year is not None and month is not None:
        month_items = by_month.get((year, month), {})
        candidates = list(month_items.values())
        candidates.sort(key=lambda item: item.version_no, reverse=True)
        chosen = next((item for item in candidates if item.status == "草稿"), None)
        if chosen is None:
            chosen = next(
                (item for item in candidates if item.status == "已确认"), None
            )
        if chosen is None and candidates:
            chosen = candidates[0]
    else:
        chosen = next((item for item in summaries if item.status == "草稿"), None)
        if chosen is None:
            chosen = next((item for item in summaries if item.status == "已确认"), None)
        if chosen is None and summaries:
            chosen = summaries[-1]
    notices = [
        "Q01 含税/未税口径仍待业务与财务共同签认；本页不计算合同税口径差额。",
        "Q02 正式收入依据仍待签认；当前仅支持人工来源，实际收入按已保存凭据记录汇总，开票或收款不能自动替代当月收入。",
        "Q03 月度预算审批仍待签认；决算绑定同项目同月已确认预算基准，不额外引入领导审批节点。",
        "Q04 月度决算最终确认人仍待签认；当前按能力矩阵由项目经理（settlement.confirm）确认，财务默认可录入但不能确认。",
        "Q05 人力成本规则仍待签认；当前仅支持人工录入实际成本，未按工时与费率自动计算。",
        "Q09 已确认决算不可直接覆盖；当前由具备 settlement.correct 的授权人员更正，生成新有效版本并保留历史，正式口径仍待签认。",
    ]
    effective_rows = [item for item in summaries if item.status == "已确认"]
    effective_revenue = sum(
        (item.actual_revenue for item in effective_rows), ZERO
    ).quantize(CENT)
    effective_cost = sum((item.actual_cost for item in effective_rows), ZERO).quantize(
        CENT
    )
    effective_gross = (effective_revenue - effective_cost).quantize(CENT)
    effective = s.EffectiveTotals(
        confirmed_months=len(effective_rows),
        revenue=effective_revenue,
        cost=effective_cost,
        gross=effective_gross,
        margin=budgets.margin_value(effective_gross, effective_revenue),
    )
    return s.Workspace(
        project=project_view(db, actor, row),
        categories=categories,
        months=months,
        settlements=summaries,
        selected=detail(db, chosen.id) if chosen else None,
        effective=effective,
        notices=notices,
    )


def audit_record(
    db,
    *,
    actor: int,
    request,
    action: str,
    target_id: int,
    revision: int,
    reason: str,
    before: dict,
    after: dict,
):
    audit(
        db,
        actor=actor,
        request_id=request.state.request_id,
        action=action,
        target_type="monthly_settlements",
        target_id=str(target_id),
        revision=revision,
        reason=reason,
        before=before,
        after=after,
    )


def created_result(row, idempotent=False) -> s.Created:
    return s.Created(
        id=row["id"],
        project_id=row["project_id"],
        year=row["year"],
        month=row["month"],
        version_no=row["version_no"],
        label=label_of(row["version_no"]),
        status=row["status"],
        revision=row["revision"],
        baseline_id=row["baseline_id"],
        idempotent=idempotent,
    )


def saved_result(row, idempotent=False) -> s.Saved:
    return s.Saved(
        id=row["id"],
        project_id=row["project_id"],
        year=row["year"],
        month=row["month"],
        version_no=row["version_no"],
        label=label_of(row["version_no"]),
        status=row["status"],
        revision=row["revision"],
        baseline_id=row["baseline_id"],
        idempotent=idempotent,
    )


def create(db, actor: int, request, project_id: int, data: s.Create) -> s.Created:
    project = budgets.load_project(db, actor, project_id, "settlement.edit", lock=True)
    if (data.year, data.month) not in set(budgets.period_months(project)):
        raise HTTPException(
            422, f"{data.year} 年 {data.month} 月不在项目周期内，不能创建决算。"
        )
    fingerprint = digest(f"{project_id}:{data.model_dump_json()}")
    existing = (
        db.execute(
            text(
                """SELECT * FROM monthly_settlements WHERE created_by=:creator
                AND submission=:submission"""
            ),
            {"creator": actor, "submission": data.submission},
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if existing["submission_fingerprint"] != fingerprint:
            raise HTTPException(409, "提交编号已用于其他决算请求，请核对原决算。")
        return created_result(existing, True)
    active = db.scalar(
        text(
            """SELECT id FROM monthly_settlements WHERE project_id=:project
            AND year=:year AND month=:month AND status='已确认'"""
        ),
        {"project": project_id, "year": data.year, "month": data.month},
    )
    if active:
        raise HTTPException(409, "该月决算已确认，不能新建覆盖，请由授权人员发起更正。")
    draft = db.scalar(
        text(
            """SELECT id FROM monthly_settlements WHERE project_id=:project
            AND year=:year AND month=:month AND status='草稿'"""
        ),
        {"project": project_id, "year": data.year, "month": data.month},
    )
    if draft:
        raise HTTPException(409, "该月已有决算草稿，请继续编辑并保存。")
    version_no = db.scalar(
        text(
            """SELECT COALESCE(max(version_no),0)+1 FROM monthly_settlements
            WHERE project_id=:project AND year=:year AND month=:month"""
        ),
        {"project": project_id, "year": data.year, "month": data.month},
    )
    state = compute_state(db, project, data.year, data.month, [], [], [])
    params = state_params(state)
    settlement_id = db.scalar(
        text("""INSERT INTO monthly_settlements
        (project_id,year,month,version_no,kind,status,revision,reason,baseline_id,
         budget_version_no,budget_revenue,budget_cost,budget_gross,budget_margin,
         threshold,currency,actual_revenue,actual_cost,actual_gross,revenue_variance,
         cost_variance,gross_variance,actual_margin,margin_variance,income_record_count,
         cost_record_count,created_by,submission,submission_fingerprint)
        VALUES (:project,:year,:month,:version_no,'初始','草稿',1,:reason,:baseline_id,
         :budget_version_no,:budget_revenue,:budget_cost,:budget_gross,:budget_margin,
         :threshold,:currency,:actual_revenue,:actual_cost,:actual_gross,:revenue_variance,
         :cost_variance,:gross_variance,:actual_margin,:margin_variance,:income_record_count,
         :cost_record_count,:actor,:submission,:fingerprint) RETURNING id"""),
        {
            **params,
            "project": project_id,
            "year": data.year,
            "month": data.month,
            "version_no": version_no,
            "reason": data.reason.strip(),
            "actor": actor,
            "submission": data.submission,
            "fingerprint": fingerprint,
        },
    )
    insert_state(db, settlement_id, project_id, data.year, data.month, actor, state)
    row = find_settlement(db, settlement_id)
    audit_record(
        db,
        actor=actor,
        request=request,
        action="settlement.create",
        target_id=settlement_id,
        revision=1,
        reason="决算编制",
        before={},
        after={
            "settlement_id": settlement_id,
            "version_no": version_no,
            "year": data.year,
            "month": data.month,
            "status": "草稿",
            "baseline_id": params["baseline_id"],
            "budget_version_no": params["budget_version_no"],
            "budget_revenue": str(params["budget_revenue"]),
            "budget_cost": str(params["budget_cost"]),
            "currency": params["currency"],
            "threshold": str(params["threshold"]),
        },
    )
    db.commit()
    return created_result(row)


def save(db, actor: int, request, settlement_id: int, data: s.Save) -> s.Saved:
    initial = find_settlement(db, settlement_id)
    project = budgets.load_project(
        db, actor, initial["project_id"], "settlement.edit", lock=True
    )
    row = (
        db.execute(
            text("SELECT * FROM monthly_settlements WHERE id=:id FOR UPDATE"),
            {"id": settlement_id},
        )
        .mappings()
        .one()
    )
    fingerprint = digest(f"{settlement_id}:{data.model_dump_json()}")
    existing = (
        db.execute(
            text("SELECT * FROM monthly_settlements WHERE last_save_key=:key"),
            {"key": data.idempotency_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if (
            existing["id"] != settlement_id
            or existing["last_save_fingerprint"] != fingerprint
        ):
            raise HTTPException(409, "幂等键已用于其他保存请求，请刷新后重试。")
        return saved_result(existing, True)
    if row["revision"] != data.revision:
        raise HTTPException(409, "决算已变更，请刷新后重试。")
    if row["status"] != "草稿":
        raise HTTPException(409, "已确认决算禁止覆盖，历史版本只读；请使用授权更正。")
    state = compute_state(
        db,
        project,
        row["year"],
        row["month"],
        data.income_records,
        data.cost_records,
        data.variance_reasons,
    )
    params = state_params(state)
    new_revision = row["revision"] + 1
    db.execute(
        text("""UPDATE monthly_settlements SET reason=CASE WHEN :reason<>'' THEN :reason
        ELSE reason END,revision=:revision,baseline_id=:baseline_id,
        budget_version_no=:budget_version_no,budget_revenue=:budget_revenue,
        budget_cost=:budget_cost,budget_gross=:budget_gross,budget_margin=:budget_margin,
        threshold=:threshold,currency=:currency,actual_revenue=:actual_revenue,
        actual_cost=:actual_cost,actual_gross=:actual_gross,revenue_variance=:revenue_variance,
        cost_variance=:cost_variance,gross_variance=:gross_variance,
        actual_margin=:actual_margin,margin_variance=:margin_variance,
        income_record_count=:income_record_count,cost_record_count=:cost_record_count,
        last_save_key=:key,last_save_fingerprint=:fingerprint,updated_at=now()
        WHERE id=:id"""),
        {
            **params,
            "id": settlement_id,
            "reason": data.reason.strip(),
            "revision": new_revision,
            "key": data.idempotency_key,
            "fingerprint": fingerprint,
        },
    )
    insert_state(
        db, settlement_id, row["project_id"], row["year"], row["month"], actor, state
    )
    updated = find_settlement(db, settlement_id)
    audit_record(
        db,
        actor=actor,
        request=request,
        action="settlement.save",
        target_id=settlement_id,
        revision=new_revision,
        reason="决算编制",
        before={
            "settlement_id": settlement_id,
            "version_no": row["version_no"],
            "status": row["status"],
            "budget_revenue": str(row["budget_revenue"]),
            "budget_cost": str(row["budget_cost"]),
            "actual_revenue": str(row["actual_revenue"]),
            "actual_cost": str(row["actual_cost"]),
            "gross": str(row["actual_gross"]),
            "line_count": row["income_record_count"] + row["cost_record_count"],
        },
        after={
            "settlement_id": settlement_id,
            "version_no": row["version_no"],
            "status": "草稿",
            "baseline_id": params["baseline_id"],
            "budget_version_no": params["budget_version_no"],
            "budget_revenue": str(params["budget_revenue"]),
            "budget_cost": str(params["budget_cost"]),
            "actual_revenue": str(params["actual_revenue"]),
            "actual_cost": str(params["actual_cost"]),
            "actual_gross": str(params["actual_gross"]),
            "gross_variance": str(params["gross_variance"]),
            "income_record_count": params["income_record_count"],
            "cost_record_count": params["cost_record_count"],
            "line_count": params["income_record_count"] + params["cost_record_count"],
            "currency": params["currency"],
            "threshold": str(params["threshold"]),
        },
    )
    db.commit()
    return saved_result(updated)


def existing_records(db, settlement_id: int):
    income = (
        db.execute(
            text("""SELECT category_code,attribution,amount,source_type,source_reference,
            reason FROM project_income_records WHERE settlement_id=:id
            ORDER BY source_line_no"""),
            {"id": settlement_id},
        )
        .mappings()
        .all()
    )
    cost = (
        db.execute(
            text("""SELECT category_code,attribution,amount,source_type,source_reference,
            reason FROM project_cost_records WHERE settlement_id=:id
            ORDER BY source_line_no"""),
            {"id": settlement_id},
        )
        .mappings()
        .all()
    )
    return income, cost


def to_inputs(rows) -> list[s.SourceRecordInput]:
    return [
        s.SourceRecordInput(
            category_code=row["category_code"],
            attribution=row["attribution"],
            amount=row["amount"],
            source_type=row["source_type"],
            source_reference=row["source_reference"],
            reason=row["reason"],
        )
        for row in rows
    ]


def existing_reasons(db, settlement_id: int) -> list[s.VarianceReasonInput]:
    rows = db.execute(
        text(
            "SELECT category_code,attribution,variance_reason FROM settlement_lines "
            "WHERE settlement_id=:id ORDER BY id"
        ),
        {"id": settlement_id},
    ).all()
    return [
        s.VarianceReasonInput(
            category_code=row.category_code,
            attribution=row.attribution,
            reason=row.variance_reason,
        )
        for row in rows
        if row.variance_reason
    ]


def require_variance_reasons(state, baseline) -> None:
    if baseline is None:
        return
    for line in state["lines"]:
        if line["variance_amount"] != ZERO and not line["variance_reason"].strip():
            name = f"{line['category_name']}（{line['attribution']}）"
            raise HTTPException(
                422,
                f"{name}实际数与预算基准存在差异，请填写差异原因后再保存或确认。",
            )


def confirm(db, actor: int, request, settlement_id: int, data: s.Confirm) -> s.Action:
    initial = find_settlement(db, settlement_id)
    project = budgets.load_project(
        db, actor, initial["project_id"], "settlement.confirm", lock=True
    )
    row = (
        db.execute(
            text("SELECT * FROM monthly_settlements WHERE id=:id FOR UPDATE"),
            {"id": settlement_id},
        )
        .mappings()
        .one()
    )
    fingerprint = digest(f"{settlement_id}:{data.model_dump_json()}")
    existing = (
        db.execute(
            text("SELECT * FROM monthly_settlements WHERE confirm_key=:key"),
            {"key": data.idempotency_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if (
            existing["id"] != settlement_id
            or existing["confirm_fingerprint"] != fingerprint
        ):
            raise HTTPException(409, "幂等键已用于其他确认请求，请刷新后重试。")
        return s.Action.model_validate(existing["confirm_result"]).model_copy(
            update={"idempotent": True}
        )
    if row["revision"] != data.revision:
        raise HTTPException(409, "决算已变更，请刷新后重试。")
    if row["status"] != "草稿":
        raise HTTPException(409, "仅草稿决算可确认；已确认决算请使用授权更正。")
    baseline = baseline_for(db, project.id, row["year"], row["month"])
    if baseline is None:
        raise HTTPException(409, "缺少同项目同月预算基准，不能确认决算。")
    income, cost = existing_records(db, settlement_id)
    state = compute_state(
        db,
        project,
        row["year"],
        row["month"],
        to_inputs(income),
        to_inputs(cost),
        existing_reasons(db, settlement_id),
    )
    require_variance_reasons(state, state["baseline"])
    params = state_params(state)
    new_revision = row["revision"] + 1
    db.execute(
        text("""UPDATE monthly_settlements SET status='已确认',revision=:revision,
        baseline_id=:baseline_id,budget_version_no=:budget_version_no,
        budget_revenue=:budget_revenue,budget_cost=:budget_cost,budget_gross=:budget_gross,
        budget_margin=:budget_margin,threshold=:threshold,currency=:currency,
        actual_revenue=:actual_revenue,actual_cost=:actual_cost,actual_gross=:actual_gross,
        revenue_variance=:revenue_variance,cost_variance=:cost_variance,
        gross_variance=:gross_variance,actual_margin=:actual_margin,
        margin_variance=:margin_variance,income_record_count=:income_record_count,
        cost_record_count=:cost_record_count,confirmed_by=:actor,confirmed_at=now(),
        confirm_key=:key,confirm_fingerprint=:fingerprint,updated_at=now()
        WHERE id=:id"""),
        {
            **params,
            "id": settlement_id,
            "revision": new_revision,
            "actor": actor,
            "key": data.idempotency_key,
            "fingerprint": fingerprint,
        },
    )
    insert_state(db, settlement_id, project.id, row["year"], row["month"], actor, state)
    result = s.Action(settlement=detail(db, settlement_id), idempotent=False)
    db.execute(
        text(
            "UPDATE monthly_settlements SET confirm_result=CAST(:result AS jsonb) WHERE id=:id"
        ),
        {"id": settlement_id, "result": result.model_dump_json()},
    )
    audit_record(
        db,
        actor=actor,
        request=request,
        action="settlement.confirm",
        target_id=settlement_id,
        revision=new_revision,
        reason="决算确认",
        before={
            "settlement_id": settlement_id,
            "version_no": row["version_no"],
            "status": row["status"],
            "budget_revenue": str(row["budget_revenue"]),
            "budget_cost": str(row["budget_cost"]),
            "actual_revenue": str(row["actual_revenue"]),
            "actual_cost": str(row["actual_cost"]),
            "gross": str(row["actual_gross"]),
        },
        after={
            "settlement_id": settlement_id,
            "version_no": row["version_no"],
            "status": "已确认",
            "baseline_id": params["baseline_id"],
            "budget_version_no": params["budget_version_no"],
            "budget_revenue": str(params["budget_revenue"]),
            "budget_cost": str(params["budget_cost"]),
            "budget_gross": str(params["budget_gross"]),
            "actual_revenue": str(params["actual_revenue"]),
            "actual_cost": str(params["actual_cost"]),
            "actual_gross": str(params["actual_gross"]),
            "revenue_variance": str(params["revenue_variance"]),
            "cost_variance": str(params["cost_variance"]),
            "gross_variance": str(params["gross_variance"]),
            "actual_margin": (
                str(params["actual_margin"])
                if params["actual_margin"] is not None
                else None
            ),
            "income_record_count": params["income_record_count"],
            "cost_record_count": params["cost_record_count"],
            "currency": params["currency"],
            "threshold": str(params["threshold"]),
        },
    )
    db.commit()
    return result


def correction_signature(income, cost, reasons: dict[tuple[str, str], str]):
    def normalized(rows):
        return [
            (
                row["category_code"],
                row["attribution"],
                str(Decimal(row["amount"]).quantize(CENT)),
                row["source_type"],
                row["source_reference"].strip(),
                row["reason"].strip(),
            )
            for row in rows
        ]

    return (
        normalized(income),
        normalized(cost),
        sorted((key, value.strip()) for key, value in reasons.items() if value.strip()),
    )


def correct(db, actor: int, request, settlement_id: int, data: s.Correct) -> s.Action:
    initial = find_settlement(db, settlement_id)
    project = budgets.load_project(
        db, actor, initial["project_id"], "settlement.correct", lock=True
    )
    row = (
        db.execute(
            text("SELECT * FROM monthly_settlements WHERE id=:id FOR UPDATE"),
            {"id": settlement_id},
        )
        .mappings()
        .one()
    )
    fingerprint = digest(f"{settlement_id}:{data.model_dump_json()}")
    existing = (
        db.execute(
            text("SELECT * FROM monthly_settlements WHERE correction_key=:key"),
            {"key": data.idempotency_key},
        )
        .mappings()
        .one_or_none()
    )
    if existing:
        if (
            existing["base_settlement_id"] != settlement_id
            or existing["correction_fingerprint"] != fingerprint
        ):
            raise HTTPException(409, "幂等键已用于其他更正请求，请刷新后重试。")
        return s.Action.model_validate(existing["correction_result"]).model_copy(
            update={"idempotent": True}
        )
    if row["status"] != "已确认":
        raise HTTPException(409, "仅当前有效确认决算可更正；历史版本或草稿不可更正。")
    if row["revision"] != data.revision:
        raise HTTPException(409, "决算已变更，请刷新后重试。")
    reason = data.reason.strip()
    if not reason:
        raise HTTPException(422, "更正决算须填写更正原因。")
    baseline = baseline_for(db, project.id, row["year"], row["month"])
    if baseline is None:
        raise HTTPException(409, "缺少同项目同月预算基准，不能更正决算。")
    state = compute_state(
        db,
        project,
        row["year"],
        row["month"],
        data.income_records,
        data.cost_records,
        data.variance_reasons,
    )
    require_variance_reasons(state, state["baseline"])
    old_income, old_cost = existing_records(db, settlement_id)
    old_reasons_rows = db.execute(
        text(
            "SELECT category_code,attribution,variance_reason FROM settlement_lines WHERE settlement_id=:id"
        ),
        {"id": settlement_id},
    ).all()
    old_reasons = {
        (line.category_code, line.attribution): line.variance_reason
        for line in old_reasons_rows
    }
    new_reasons = {
        (line["category_code"], line["attribution"]): line["variance_reason"]
        for line in state["lines"]
    }
    if correction_signature(old_income, old_cost, old_reasons) == correction_signature(
        state["income_records"], state["cost_records"], new_reasons
    ):
        raise HTTPException(
            409, "更正后的来源、金额和差异原因与原决算一致，无需生成新版本。"
        )
    params = state_params(state)
    version_no = db.scalar(
        text(
            """SELECT COALESCE(max(version_no),0)+1 FROM monthly_settlements
            WHERE project_id=:project AND year=:year AND month=:month"""
        ),
        {"project": project.id, "year": row["year"], "month": row["month"]},
    )
    db.execute(
        text("""UPDATE monthly_settlements SET status='历史',revision=:revision,
        updated_at=now() WHERE id=:id"""),
        {"id": settlement_id, "revision": row["revision"] + 1},
    )
    submission = uuid4()
    new_id = db.scalar(
        text("""INSERT INTO monthly_settlements
        (project_id,year,month,version_no,kind,status,revision,reason,baseline_id,
         budget_version_no,budget_revenue,budget_cost,budget_gross,budget_margin,
         threshold,currency,actual_revenue,actual_cost,actual_gross,revenue_variance,
         cost_variance,gross_variance,actual_margin,margin_variance,income_record_count,
         cost_record_count,created_by,confirmed_by,confirmed_at,base_settlement_id,
         submission,submission_fingerprint,correction_key,correction_fingerprint)
        VALUES (:project,:year,:month,:version_no,'更正','已确认',1,:reason,:baseline_id,
         :budget_version_no,:budget_revenue,:budget_cost,:budget_gross,:budget_margin,
         :threshold,:currency,:actual_revenue,:actual_cost,:actual_gross,:revenue_variance,
         :cost_variance,:gross_variance,:actual_margin,:margin_variance,:income_record_count,
         :cost_record_count,:actor,:actor,now(),:base,:submission,:submission_fp,:key,:fingerprint)
        RETURNING id"""),
        {
            **params,
            "project": project.id,
            "year": row["year"],
            "month": row["month"],
            "version_no": version_no,
            "reason": reason,
            "actor": actor,
            "base": settlement_id,
            "submission": submission,
            "submission_fp": digest(f"correction:{submission}"),
            "key": data.idempotency_key,
            "fingerprint": fingerprint,
        },
    )
    db.execute(
        text("UPDATE monthly_settlements SET superseded_by_id=:new WHERE id=:old"),
        {"new": new_id, "old": settlement_id},
    )
    insert_state(db, new_id, project.id, row["year"], row["month"], actor, state)
    result = s.Action(settlement=detail(db, new_id), idempotent=False)
    db.execute(
        text(
            "UPDATE monthly_settlements SET correction_result=CAST(:result AS jsonb) WHERE id=:id"
        ),
        {"id": new_id, "result": result.model_dump_json()},
    )
    audit_record(
        db,
        actor=actor,
        request=request,
        action="settlement.correct",
        target_id=new_id,
        revision=1,
        reason="决算更正",
        before={
            "settlement_id": settlement_id,
            "version_no": row["version_no"],
            "status": row["status"],
            "budget_revenue": str(row["budget_revenue"]),
            "budget_cost": str(row["budget_cost"]),
            "actual_revenue": str(row["actual_revenue"]),
            "actual_cost": str(row["actual_cost"]),
            "gross": str(row["actual_gross"]),
        },
        after={
            "settlement_id": new_id,
            "version_no": version_no,
            "status": "已确认",
            "baseline_id": params["baseline_id"],
            "budget_version_no": params["budget_version_no"],
            "budget_revenue": str(params["budget_revenue"]),
            "budget_cost": str(params["budget_cost"]),
            "budget_gross": str(params["budget_gross"]),
            "actual_revenue": str(params["actual_revenue"]),
            "actual_cost": str(params["actual_cost"]),
            "actual_gross": str(params["actual_gross"]),
            "revenue_variance": str(params["revenue_variance"]),
            "cost_variance": str(params["cost_variance"]),
            "gross_variance": str(params["gross_variance"]),
            "base_settlement_id": settlement_id,
            "superseded_id": settlement_id,
            "income_record_count": params["income_record_count"],
            "cost_record_count": params["cost_record_count"],
            "currency": params["currency"],
            "threshold": str(params["threshold"]),
        },
    )
    db.commit()
    return result
