from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import ALEMBIC_INI
from app.main import create_app
from tests.test_access import API, PASSWORD, assign, login
from tests.test_customers import CONTRACTS, DEAL
from tests.test_people import create

pytest_plugins = ["tests.test_customers", "tests.test_people"]
PROJECTS = API + "projects"
BUDGETS = API + "budgets"
SETTLEMENTS = API + "settlements"
REVENUE = "software_revenue"
LABOR = "labor"


def record(code, attribution, amount, reference, reason, source_type="人工"):
    return {
        "category_code": code,
        "attribution": attribution,
        "amount": str(amount),
        "source_type": source_type,
        "source_reference": reference,
        "reason": reason,
    }


def reason(code, attribution, text):
    return {"category_code": code, "attribution": attribution, "reason": text}


def budget_line(month, code, attribution, amount):
    return {
        "year": 2026,
        "month": month,
        "category_code": code,
        "attribution": attribution,
        "amount": str(amount),
    }


@pytest.fixture
def workspace_project(sales):
    admin, pm, engine = sales
    assert create(admin, 3, position_id=2, account_id=1).is_success
    assert pm.post(CONTRACTS, json=DEAL).is_success
    data = {
        "submission": str(uuid4()),
        "customer_id": 1,
        "contract_id": 1,
        "contract_revision": 1,
        "name": "月度决算项目",
        "kind": "软件定制",
        "lead_id": 1,
        "template_id": 1,
        "hours": "128.50",
        "starts_on": "2026-01-01",
        "ends_on": "2026-12-31",
    }
    response = pm.post(PROJECTS, json=data)
    assert response.status_code == 200, response.text
    return admin, pm, engine, data


def setup_budget(client, revenue="100000.00", cost="60000.00", all_months=True):
    created = client.post(
        f"{PROJECTS}/1/budgets",
        json={"submission": str(uuid4()), "kind": "初始", "reason": ""},
    )
    assert created.is_success, created.text
    version = created.json()["id"]
    saved = client.patch(
        f"{BUDGETS}/{version}",
        json={
            "revision": 1,
            "idempotency_key": str(uuid4()),
            "lines": [
                budget_line(1, REVENUE, "软件", revenue),
                budget_line(1, LABOR, "软件", cost),
            ],
        },
    )
    assert saved.is_success, saved.text
    confirmed = client.post(
        f"{BUDGETS}/{version}/confirm",
        json={
            "revision": 2,
            "idempotency_key": str(uuid4()),
            "year": 2026,
            "month": 1,
        },
    )
    assert confirmed.is_success, confirmed.text
    baseline_id = confirmed.json()["baselines"][0]["id"]
    if all_months:
        rest = client.post(
            f"{BUDGETS}/{version}/confirm",
            json={"revision": 3, "idempotency_key": str(uuid4())},
        )
        assert rest.is_success, rest.text
    return version, baseline_id


def create_settlement(client, month=1, year=2026, key=None):
    return client.post(
        f"{PROJECTS}/1/settlements",
        json={
            "submission": str(key or uuid4()),
            "year": year,
            "month": month,
            "reason": "一月决算",
        },
    )


def save_settlement(
    client,
    settlement_id,
    revision,
    key=None,
    income=None,
    cost=None,
    reasons=None,
    version_reason="",
):
    return client.patch(
        f"{SETTLEMENTS}/{settlement_id}",
        json={
            "revision": revision,
            "idempotency_key": str(key or uuid4()),
            "reason": version_reason,
            "income_records": income or [],
            "cost_records": cost or [],
            "variance_reasons": reasons or [],
        },
    )


def confirm_settlement(client, settlement_id, revision, key=None):
    return client.post(
        f"{SETTLEMENTS}/{settlement_id}/confirm",
        json={
            "revision": revision,
            "idempotency_key": str(key or uuid4()),
        },
    )


def correct_settlement(
    client,
    settlement_id,
    revision,
    key=None,
    reason_text="更正凭据金额",
    income=None,
    cost=None,
    reasons=None,
):
    return client.post(
        f"{SETTLEMENTS}/{settlement_id}/correct",
        json={
            "revision": revision,
            "idempotency_key": str(key or uuid4()),
            "reason": reason_text,
            "income_records": income or [],
            "cost_records": cost or [],
            "variance_reasons": reasons or [],
        },
    )


def enable_correction(admin, role="pm"):
    roles = admin.get(API + "roles").json()["items"]
    current = next(item for item in roles if item["code"] == role)
    capabilities = [item["code"] for item in current["options"] if item["enabled"]]
    if "settlement.correct" not in capabilities:
        capabilities.append("settlement.correct")
    response = admin.put(
        f"{API}roles/{role}/capabilities",
        json={
            "revision": current["revision"],
            "reason": "制度调整",
            "capabilities": capabilities,
        },
    )
    assert response.is_success, response.text


def core_payload():
    return {
        "income": [
            record(REVENUE, "软件", "100000.00", "收入确认单-001", "一月基础交付"),
            record(
                REVENUE,
                "软件",
                "50000.00",
                "客户增补确认单-001",
                "客户增补开发",
            ),
        ],
        "cost": [
            record(LABOR, "软件", "60000.00", "人力成本分摊单-001", "一月项目投入")
        ],
        "reasons": [reason(REVENUE, "软件", "客户增补开发 5 万")],
    }


def test_flow_snapshot_variance_and_budget_history(workspace_project):
    admin, pm, engine, _data = workspace_project
    budget_version, baseline_id = setup_budget(pm)
    paths = pm.get("/openapi.json").json()["paths"]
    assert "409" in paths[f"{SETTLEMENTS}/{{id}}/confirm"]["post"]["responses"]
    assert "409" in paths[f"{SETTLEMENTS}/{{id}}/correct"]["post"]["responses"]
    empty = pm.get(f"{PROJECTS}/1/settlements?year=2026&month=1")
    assert empty.status_code == 200, empty.text
    assert empty.json()["selected"] is None
    assert empty.json()["months"][0]["has_baseline"] is True
    assert empty.json()["effective"]["confirmed_months"] == 0
    created = create_settlement(pm)
    assert created.status_code == 200, created.text
    settlement_id = created.json()["id"]
    assert created.json()["baseline_id"] == baseline_id
    assert created.json()["label"] == "V1"

    payload = core_payload()
    saved = save_settlement(pm, settlement_id, 1, **payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 2
    before = pm.get(f"{PROJECTS}/1/settlements?year=2026&month=1").json()
    selected = before["selected"]
    assert selected["status"] == "草稿"
    assert selected["income_record_count"] == 2
    assert selected["cost_record_count"] == 1
    lines = {
        (item["category_code"], item["attribution"]): item for item in selected["lines"]
    }
    software = lines[(REVENUE, "软件")]
    assert (
        software["budget_amount"],
        software["actual_amount"],
        software["variance_amount"],
    ) == ("100000.00", "150000.00", "50000.00")
    assert software["variance_reason"] == "客户增补开发 5 万"
    assert len(software["source_snapshot"]) == 2
    assert software["source_snapshot"][1]["source_reference"] == "客户增补确认单-001"
    assert lines[(LABOR, "软件")]["actual_amount"] == "60000.00"
    assert lines[(LABOR, "软件")]["variance_amount"] == "0.00"
    confirm_key = str(uuid4())
    confirmed = confirm_settlement(pm, settlement_id, 2, key=confirm_key)
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()["settlement"]
    assert body["status"] == "已确认"
    assert (
        body["budget_revenue"],
        body["budget_cost"],
        body["budget_gross"],
        body["budget_margin"],
    ) == ("100000.00", "60000.00", "40000.00", "40.00")
    assert (
        body["actual_revenue"],
        body["actual_cost"],
        body["actual_gross"],
        body["actual_margin"],
    ) == ("150000.00", "60000.00", "90000.00", "60.00")
    assert (
        body["revenue_variance"],
        body["gross_variance"],
        body["margin_variance"],
    ) == (
        "50000.00",
        "50000.00",
        "20.00",
    )
    assert body["baseline_id"] == baseline_id
    replay = confirm_settlement(pm, settlement_id, 2, key=confirm_key)
    assert replay.status_code == 200 and replay.json()["idempotent"] is True
    assert replay.json()["settlement"]["id"] == settlement_id
    workspace = pm.get(f"{PROJECTS}/1/settlements?year=2026&month=1").json()
    assert workspace["selected"]["id"] == settlement_id
    assert workspace["effective"] == {
        "confirmed_months": 1,
        "revenue": "150000.00",
        "cost": "60000.00",
        "gross": "90000.00",
        "margin": "60.00",
    }
    budgets = pm.get(f"{PROJECTS}/1/budgets").json()
    assert budgets["version"]["total_revenue"] == "100000.00"
    assert budgets["version"]["total_cost"] == "60000.00"
    assert budgets["version"]["id"] == budget_version
    assert budgets["baselines"][0]["revenue"] == "100000.00"
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT revenue,cost,gross FROM monthly_baselines WHERE id=:id"),
            {"id": baseline_id},
        ).one()
        assert tuple(row) == (100000, 60000, 40000)
    events = admin.get(API + "audit-events?action=settlement.confirm").json()
    assert events["total"] == 1
    assert events["items"][0]["after"]["actual_gross"] == ["90000.00"]


def test_missing_budget_rejects_confirm_and_late_binding(workspace_project):
    _admin, pm, _engine, _data = workspace_project
    created = create_settlement(pm)
    assert created.status_code == 200, created.text
    assert created.json()["baseline_id"] is None
    settlement_id = created.json()["id"]
    saved = save_settlement(pm, settlement_id, 1, **core_payload())
    assert saved.status_code == 200, saved.text
    refused = confirm_settlement(pm, settlement_id, 2)
    assert refused.status_code == 409
    assert "缺少同项目同月预算基准" in refused.json()["message"]
    assert (
        pm.get(f"{PROJECTS}/1/settlements?year=2026&month=1").json()["effective"][
            "confirmed_months"
        ]
        == 0
    )
    setup_budget(pm, all_months=False)
    rebound = save_settlement(pm, settlement_id, 2, **core_payload())
    assert rebound.status_code == 200, rebound.text
    assert rebound.json()["revision"] == 3
    assert rebound.json()["baseline_id"] is not None
    confirmed = confirm_settlement(pm, settlement_id, 3)
    assert confirmed.status_code == 200, confirmed.text
    assert (
        confirmed.json()["settlement"]["baseline_id"] == rebound.json()["baseline_id"]
    )
    assert confirmed.json()["settlement"]["budget_revenue"] == "100000.00"


def test_idempotency_validation_concurrency_and_rollback(workspace_project):
    _admin, pm, engine, _data = workspace_project
    setup_budget(pm)
    submission = str(uuid4())
    first = create_settlement(pm, key=submission)
    assert first.is_success, first.text
    again = create_settlement(pm, key=submission)
    assert again.is_success and again.json()["idempotent"] is True
    assert again.json()["id"] == first.json()["id"]
    changed = pm.post(
        f"{PROJECTS}/1/settlements",
        json={
            "submission": submission,
            "year": 2026,
            "month": 1,
            "reason": "另一请求",
        },
    )
    assert changed.status_code == 409
    settlement_id = first.json()["id"]
    for bad in [
        {"income": [record(LABOR, "软件", "1.00", "REF", "错科目")]},
        {"income": [record(REVENUE, "软件", "1.00", " ", "缺凭据")]},
        {"income": [record(REVENUE, "软件", "1.00", "REF", " ")]},
        {"income": [record(REVENUE, "软件", "-1.00", "REF", "负数")]},
        {"income": [record(REVENUE, "软件", "1.001", "REF", "三位小数")]},
        {"reasons": [reason(REVENUE, "软件", "一"), reason(REVENUE, "软件", "二")]},
    ]:
        response = save_settlement(pm, settlement_id, 1, **bad)
        assert response.status_code == 422, bad
    save_key = str(uuid4())
    payload = core_payload() | {"reasons": []}
    saved = save_settlement(pm, settlement_id, 1, key=save_key, **payload)
    assert saved.is_success, saved.text
    replay_save = save_settlement(pm, settlement_id, 1, key=save_key, **payload)
    assert replay_save.is_success and replay_save.json()["idempotent"] is True
    assert replay_save.json()["revision"] == 2
    reused = save_settlement(
        pm,
        settlement_id,
        2,
        key=save_key,
        **(payload | {"version_reason": "不同内容"}),
    )
    assert reused.status_code == 409
    incomplete = confirm_settlement(pm, settlement_id, 2)
    assert incomplete.status_code == 422
    assert "差异原因" in incomplete.json()["message"]
    fixed = save_settlement(pm, settlement_id, 2, **core_payload())
    assert fixed.is_success, fixed.text
    confirmed = confirm_settlement(pm, settlement_id, 3)
    assert confirmed.is_success, confirmed.text
    assert save_settlement(pm, settlement_id, 4, **core_payload()).status_code == 409
    assert create_settlement(pm).status_code == 409
    confirmed_row = pm.get(
        f"{PROJECTS}/1/settlements?settlement_id={settlement_id}"
    ).json()["selected"]
    assert confirmed_row["revision"] == 4

    february = create_settlement(pm, month=2).json()["id"]
    saved_feb = save_settlement(pm, february, 1)
    assert saved_feb.is_success, saved_feb.text
    with TestClient(create_app(pm.app.state.settings)) as second_pm:
        assert login(second_pm, "user")
        gate = Barrier(2)
        keys = [str(uuid4()), str(uuid4())]

        def approve(pair):
            client, key = pair
            gate.wait()
            response = confirm_settlement(client, february, 2, key=key)
            return client, key, response

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(approve, [(pm, keys[0]), (second_pm, keys[1])]))
        assert sorted(item[2].status_code for item in results) == [200, 409]
        winner_client, winner_key, _winner = next(
            item for item in results if item[2].status_code == 200
        )
        retry = confirm_settlement(winner_client, february, 2, key=winner_key)
        assert retry.status_code == 200 and retry.json()["idempotent"] is True
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM monthly_settlements WHERE project_id=1 "
                    "AND year=2026 AND month=2 AND status='已确认'"
                )
            )
            == 1
        )

    march = create_settlement(pm, month=3).json()["id"]
    march_payload = core_payload()
    march_payload["reasons"].append(reason(LABOR, "软件", "预算未列支的人力投入"))
    assert save_settlement(pm, march, 1, **march_payload).is_success
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT reject_settlement "
                "CHECK(action<>'settlement.confirm') NOT VALID"
            )
        )
    failed_key = str(uuid4())
    failed = confirm_settlement(pm, march, 2, key=failed_key)
    assert failed.status_code == 503
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text("SELECT status FROM monthly_settlements WHERE id=:id"),
                {"id": march},
            )
            == "草稿"
        )
        assert (
            conn.scalar(
                text("SELECT revision FROM monthly_settlements WHERE id=:id"),
                {"id": march},
            )
            == 2
        )
        assert (
            conn.scalar(
                text("SELECT count(*) FROM monthly_settlements WHERE confirm_key=:key"),
                {"key": failed_key},
            )
            == 0
        )
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM project_income_records WHERE settlement_id=:id"
                ),
                {"id": march},
            )
            == 2
        )
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DROP CONSTRAINT reject_settlement"))
    retried = confirm_settlement(pm, march, 2, key=failed_key)
    assert retried.is_success, retried.text


def test_authorized_correction_versions_and_effective_totals(workspace_project):
    admin, pm, engine, _data = workspace_project
    setup_budget(pm)
    settlement_id = create_settlement(pm).json()["id"]
    assert save_settlement(pm, settlement_id, 1, **core_payload()).is_success
    confirmed = confirm_settlement(pm, settlement_id, 2)
    assert confirmed.is_success, confirmed.text
    initial_payload = core_payload()
    forbidden = correct_settlement(
        pm, settlement_id, 3, **initial_payload, reason_text="未授权先尝试"
    )
    assert forbidden.status_code == 403
    enable_correction(admin)
    same = correct_settlement(
        pm, settlement_id, 3, **initial_payload, reason_text="没有变化"
    )
    assert same.status_code == 409
    revised_income = [
        record(REVENUE, "软件", "100000.00", "收入确认单-001", "一月基础交付"),
        record(
            REVENUE,
            "软件",
            "60000.00",
            "客户增补确认单-002",
            "客户增补开发（核对后）",
        ),
    ]
    revised_cost = [
        record(
            LABOR, "软件", "55000.00", "人力成本分摊单-002", "一月项目投入（核对后）"
        )
    ]
    revised_reasons = [
        reason(REVENUE, "软件", "客户增补开发 6 万"),
        reason(LABOR, "软件", "核对后人力成本节约 5000 元"),
    ]
    key = str(uuid4())
    corrected = correct_settlement(
        pm,
        settlement_id,
        3,
        key=key,
        reason_text="核对增补确认单金额",
        income=revised_income,
        cost=revised_cost,
        reasons=revised_reasons,
    )
    assert corrected.status_code == 200, corrected.text
    new = corrected.json()["settlement"]
    assert new["kind"] == "更正" and new["status"] == "已确认"
    assert new["version_no"] == 2 and new["label"] == "V2"
    assert new["base_settlement_id"] == settlement_id
    assert new["reason"] == "核对增补确认单金额"
    assert (new["actual_revenue"], new["actual_cost"], new["actual_gross"]) == (
        "160000.00",
        "55000.00",
        "105000.00",
    )
    assert new["actual_margin"] == "65.63"
    assert new["budget_revenue"] == "100000.00"
    assert new["baseline_id"] == confirmed.json()["settlement"]["baseline_id"]
    replay = correct_settlement(
        pm,
        settlement_id,
        3,
        key=key,
        reason_text="核对增补确认单金额",
        income=revised_income,
        cost=revised_cost,
        reasons=revised_reasons,
    )
    assert replay.status_code == 200, replay.text
    assert replay.json()["idempotent"] is True
    assert replay.json()["settlement"]["id"] == new["id"]
    workspace = pm.get(f"{PROJECTS}/1/settlements?year=2026&month=1").json()
    assert workspace["selected"]["id"] == new["id"]
    assert len(workspace["settlements"]) == 2
    statuses = {item["version_no"]: item["status"] for item in workspace["settlements"]}
    assert statuses == {1: "历史", 2: "已确认"}
    assert workspace["effective"] == {
        "confirmed_months": 1,
        "revenue": "160000.00",
        "cost": "55000.00",
        "gross": "105000.00",
        "margin": "65.63",
    }
    old = pm.get(f"{PROJECTS}/1/settlements?settlement_id={settlement_id}").json()[
        "selected"
    ]
    assert old["status"] == "历史" and old["superseded_by_id"] == new["id"]
    assert old["actual_revenue"] == "150000.00"
    assert old["budget_revenue"] == "100000.00"
    assert old["lines"][0]["budget_amount"] == "100000.00"
    stale = correct_settlement(
        pm, settlement_id, 3, **initial_payload, reason_text="旧版"
    )
    assert stale.status_code == 409
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM monthly_settlements WHERE project_id=1 "
                    "AND year=2026 AND month=1 AND status='已确认'"
                )
            )
            == 1
        )
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM monthly_settlements WHERE project_id=1 "
                    "AND year=2026 AND month=1"
                )
            )
            == 2
        )
        assert (
            conn.scalar(
                text(
                    "SELECT sum(actual_revenue) FROM monthly_settlements "
                    "WHERE project_id=1 AND status='已确认'"
                )
            )
            == 160000
        )
    events = admin.get(API + "audit-events?action=settlement.correct").json()
    assert events["total"] == 1
    assert events["items"][0]["after"]["superseded_id"] == [str(settlement_id)]
    assert (
        "核对增补确认单金额"
        not in admin.get(API + "audit-events?action=settlement.correct").text
    )
    with TestClient(create_app(pm.app.state.settings)) as second_pm:
        assert login(second_pm, "user")
        gate = Barrier(2)
        keys = [str(uuid4()), str(uuid4())]
        requests = [
            (pm, keys[0], "54000.00", "并发更正成本单-A", "并发核对后人力成本 A"),
            (
                second_pm,
                keys[1],
                "53000.00",
                "并发更正成本单-B",
                "并发核对后人力成本 B",
            ),
        ]

        def revise(item):
            client, key, cost_value, reference, cost_reason = item
            gate.wait()
            response = correct_settlement(
                client,
                new["id"],
                1,
                key=key,
                reason_text="并发更正核对",
                income=revised_income,
                cost=[record(LABOR, "软件", cost_value, reference, cost_reason)],
                reasons=[
                    reason(REVENUE, "软件", "客户增补开发 6 万"),
                    reason(LABOR, "软件", cost_reason),
                ],
            )
            return (
                client,
                key,
                cost_value,
                reference,
                cost_reason,
                response,
            )

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(revise, requests))
        assert sorted(item[-1].status_code for item in results) == [200, 409]
        winner_client, winner_key, cost_value, reference, cost_reason, _response = next(
            item for item in results if item[-1].status_code == 200
        )
        replay_correction = correct_settlement(
            winner_client,
            new["id"],
            1,
            key=winner_key,
            reason_text="并发更正核对",
            income=revised_income,
            cost=[record(LABOR, "软件", cost_value, reference, cost_reason)],
            reasons=[
                reason(REVENUE, "软件", "客户增补开发 6 万"),
                reason(LABOR, "软件", cost_reason),
            ],
        )
        assert replay_correction.status_code == 200, replay_correction.text
        assert replay_correction.json()["idempotent"] is True
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM monthly_settlements WHERE project_id=1 "
                    "AND year=2026 AND month=1 AND status='已确认'"
                )
            )
            == 1
        )
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM monthly_settlements WHERE project_id=1 "
                    "AND year=2026 AND month=1"
                )
            )
            == 3
        )


def test_permissions_handover_revoke_and_contract_scope(workspace_project):
    admin, pm, engine, _data = workspace_project
    finance_employee = create(
        admin,
        5,
        department=2,
        account={"username": "finance10", "password": PASSWORD},
    )
    assert finance_employee.is_success, finance_employee.text
    finance_id = finance_employee.json()["id"]
    assert assign(admin, ["finance"], target=3).is_success
    new_pm = create(
        admin,
        6,
        position_id=2,
        account={"username": "newpm10", "password": PASSWORD},
    )
    assert new_pm.is_success, new_pm.text
    new_pm_id = new_pm.json()["id"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE accounts SET must_change_password=false "
                "WHERE username IN ('finance10','newpm10')"
            )
        )
    members = pm.patch(
        f"{PROJECTS}/1",
        json={"revision": 1, "reason": "财务参与", "member_ids": [finance_id]},
    )
    assert members.is_success, members.text
    setup_budget(pm)
    with (
        TestClient(create_app(pm.app.state.settings)) as finance,
        TestClient(create_app(pm.app.state.settings)) as successor,
    ):
        assert login(finance, "finance10")
        assert login(successor, "newpm10")
        finance_view = finance.get(f"{PROJECTS}/1/settlements")
        assert finance_view.status_code == 200, finance_view.text
        finance_project = finance_view.json()["project"]
        assert finance_project["contract"] is None
        assert finance_project["can_edit"] is True
        assert finance_project["can_confirm"] is False
        assert finance_project["can_correct"] is False
        gm_view = admin.get(f"{PROJECTS}/1/settlements")
        assert gm_view.status_code == 200, gm_view.text
        gm_project = gm_view.json()["project"]
        assert gm_project["contract"]["gross"] == "1060.00"
        assert gm_project["can_edit"] is False
        assert gm_project["can_confirm"] is False
        assert gm_project["can_correct"] is False
        created = create_settlement(finance)
        assert created.status_code == 200, created.text
        settlement_id = created.json()["id"]
        saved = save_settlement(finance, settlement_id, 1, **core_payload())
        assert saved.status_code == 200, saved.text
        assert confirm_settlement(finance, settlement_id, 2).status_code == 403
        assert (
            correct_settlement(finance, settlement_id, 2, **core_payload()).status_code
            == 403
        )
        project_revision = pm.get(f"{PROJECTS}/1").json()["revision"]
        transferred = pm.post(
            f"{PROJECTS}/1/handover",
            json={
                "revision": project_revision,
                "reason": "负责人交接",
                "lead_id": new_pm_id,
                "keep_previous": False,
            },
        )
        assert transferred.is_success, transferred.text
        assert pm.get(f"{PROJECTS}/1/settlements").status_code == 404
        assert finance.get(f"{PROJECTS}/1/settlements").status_code == 200
        successor_view = successor.get(f"{PROJECTS}/1/settlements")
        assert successor_view.status_code == 200, successor_view.text
        successor_project = successor_view.json()["project"]
        assert successor_project["can_edit"] is True
        assert successor_project["can_confirm"] is True
        assert successor_project["can_correct"] is False
        approved = confirm_settlement(successor, settlement_id, 2)
        assert approved.status_code == 200, approved.text
        assert (
            correct_settlement(
                finance, settlement_id, 3, **core_payload(), reason_text="财务尝试"
            ).status_code
            == 403
        )
        enable_correction(admin)
        revised = core_payload()
        revised["income"][1] = record(
            REVENUE,
            "软件",
            "60000.00",
            "客户增补确认单-003",
            "增补金额核对",
        )
        corrected = correct_settlement(
            successor,
            settlement_id,
            3,
            reason_text="交接后授权更正",
            **revised,
        )
        assert corrected.status_code == 200, corrected.text
        successor_project_current = successor.get(f"{PROJECTS}/1").json()
        removed = successor.patch(
            f"{PROJECTS}/1",
            json={
                "revision": successor_project_current["revision"],
                "reason": "撤回财务参与",
                "member_ids": [],
            },
        )
        assert removed.is_success, removed.text
        assert finance.get(f"{PROJECTS}/1/settlements").status_code == 404
        assert (
            save_settlement(
                finance,
                corrected.json()["settlement"]["id"],
                1,
                **revised,
            ).status_code
            == 404
        )
        enable_correction(admin, "finance")
        assert (
            correct_settlement(
                finance,
                corrected.json()["settlement"]["id"],
                1,
                **revised,
            ).status_code
            == 404
        )


def test_upgrade_downgrade_preserves_budget_data(workspace_project):
    _admin, pm, engine, _data = workspace_project
    setup_budget(pm, all_months=False)
    config = Config(str(ALEMBIC_INI))
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0007")
        assert (
            conn.scalar(text("SELECT to_regclass('public.monthly_settlements')"))
            is None
        )
        assert (
            conn.scalar(text("SELECT to_regclass('public.project_income_records')"))
            is None
        )
    assert pm.get(f"{PROJECTS}/1").status_code == 200
    budget = pm.get(f"{PROJECTS}/1/budgets")
    assert budget.status_code == 200, budget.text
    assert budget.json()["version"]["total_revenue"] == "100000.00"
    assert budget.json()["baselines"][0]["revenue"] == "100000.00"
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")
    created = create_settlement(pm)
    assert created.status_code == 200, created.text
    assert created.json()["baseline_id"] is not None
    assert save_settlement(pm, created.json()["id"], 1, **core_payload()).is_success
