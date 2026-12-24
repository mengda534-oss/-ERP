from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.database import ALEMBIC_INI
from app.main import create_app
from app.modules.budgets.service import allocate, low_margin, margin_value
from tests.test_access import API, PASSWORD, assign, login
from tests.test_customers import CONTRACTS, DEAL
from tests.test_people import create

pytest_plugins = ["tests.test_customers", "tests.test_people"]
BUDGETS = API + "budgets"
PROJECTS = API + "projects"

REVENUE = "software_revenue"
LABOR = "labor"


def line(year, month, code, attribution, amount):
    return {
        "year": year,
        "month": month,
        "category_code": code,
        "attribution": attribution,
        "amount": str(amount),
    }


def allocation(year, code, attribution, total, months=None):
    body = {
        "year": year,
        "category_code": code,
        "attribution": attribution,
        "total": str(total),
    }
    if months is not None:
        body["months"] = months
    return body


def new_budget(client, project=1, kind="初始", reason=""):
    return client.post(
        f"{PROJECTS}/{project}/budgets",
        json={"submission": str(uuid4()), "kind": kind, "reason": reason},
    )


def save(client, version, revision, **extra):
    return client.patch(
        f"{BUDGETS}/{version}",
        json={"revision": revision, "idempotency_key": str(uuid4()), **extra},
    )


def confirm(client, version, revision, key=None, **extra):
    return client.post(
        f"{BUDGETS}/{version}/confirm",
        json={
            "revision": revision,
            "idempotency_key": str(key or uuid4()),
            **extra,
        },
    )


@pytest.fixture
def setup_project(sales):
    admin, pm, engine = sales
    assert create(admin, 3, position_id=2, account_id=1).is_success
    assert pm.post(CONTRACTS, json=DEAL).is_success
    data = {
        "submission": str(uuid4()),
        "customer_id": 1,
        "contract_id": 1,
        "contract_revision": 1,
        "name": "跨年交付",
        "kind": "软件定制",
        "lead_id": 1,
        "template_id": 1,
        "hours": "128.50",
        "starts_on": "2026-12-01",
        "ends_on": "2027-02-28",
    }
    return admin, pm, engine, data


@pytest.fixture
def budget_project(setup_project):
    admin, pm, engine, data = setup_project
    data = data | {
        "name": "年度预算项目",
        "starts_on": "2026-01-01",
        "ends_on": "2026-12-31",
    }
    result = pm.post(PROJECTS, json=data)
    assert result.status_code == 200, result.text
    return admin, pm, engine, data


def test_allocation_precision():
    yearly = allocate(Decimal("840000.00"), list(range(1, 13)))
    assert set(yearly.values()) == {Decimal("70000.00")}
    share = allocate(Decimal("100.00"), [1, 2, 3])
    assert [share[month] for month in (1, 2, 3)] == [
        Decimal("33.34"),
        Decimal("33.33"),
        Decimal("33.33"),
    ]
    assert sum(share.values()) == Decimal("100.00")
    assert low_margin(Decimal("20.00"), Decimal("100.00"), Decimal("20.00")) is False
    assert low_margin(Decimal("19.99"), Decimal("100.00"), Decimal("20.00")) is True
    gross = Decimal("19999.00")
    revenue = Decimal("100000.00")
    assert margin_value(gross, revenue) == Decimal("20.00")
    assert low_margin(gross, revenue, Decimal("20.00")) is True
    assert margin_value(Decimal("-1.00"), Decimal("0.00")) is None


def test_budget_flow_and_baselines(budget_project):
    admin, pm, _engine, _data = budget_project
    paths = pm.get("/openapi.json").json()["paths"]
    assert "409" in paths[BUDGETS + "/{id}/confirm"]["post"]["responses"]
    initial = pm.get(f"{PROJECTS}/1/budgets")
    assert initial.status_code == 200, initial.text
    workspace = initial.json()
    assert workspace["version"] is None and workspace["versions"] == []
    assert workspace["project"]["status"] == "待编预算"
    assert workspace["project"]["comparison_status"] == "待确认"
    assert workspace["project"]["contract"]["gross"] == "1060.00"
    assert {c["code"] for c in workspace["categories"]} >= {
        "software_revenue",
        "other_revenue",
        "other_cost",
    }
    created = new_budget(pm)
    assert created.status_code == 200, created.text
    version = created.json()["id"]
    item = pm.get(f"{PROJECTS}/1/budgets").json()
    assert item["version"]["label"] == "V1"
    assert item["version"]["status"] == "草稿"
    payload = {
        "lines": [
            line(2026, month, REVENUE, "软件", "100000.00") for month in range(1, 13)
        ],
        "allocations": [allocation(2026, LABOR, "软件", "840000.00")],
    }
    saved = save(pm, version, 1, **payload)
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 2
    item = pm.get(f"{PROJECTS}/1/budgets").json()
    summary = item["version"]
    assert summary["total_revenue"] == "1200000.00"
    assert summary["total_cost"] == "840000.00"
    assert summary["gross"] == "360000.00"
    labor = {
        (row["year"], row["month"]): row["amount"]
        for row in summary["lines"]
        if row["category_code"] == LABOR
    }
    assert len(labor) == 12 and set(labor.values()) == {"70000.00"}
    result = confirm(pm, version, 2)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["version_status"] == "已确认"
    assert len(body["baselines"]) == 12
    for baseline in body["baselines"]:
        assert (baseline["revenue"], baseline["cost"], baseline["gross"]) == (
            "100000.00",
            "70000.00",
            "30000.00",
        )
        assert baseline["margin"] == "30.00" and not baseline["low_margin"]
    workspace = pm.get(f"{PROJECTS}/1/budgets").json()
    assert workspace["project"]["status"] == "执行中"
    assert workspace["version"]["status"] == "已确认"
    assert len(workspace["baselines"]) == 12
    events = admin.get(API + "audit-events?action=budget.confirm").json()
    assert events["total"] == 12
    assert admin.get(API + "audit-events?action=budget.create").json()["total"] == 1


def test_cross_year_and_rounding(setup_project):
    _admin, pm, _engine, data = setup_project
    patched = pm.patch(
        API + "contracts/1",
        json={
            "revision": 1,
            "starts_on": "2026-10-01",
            "ends_on": "2027-06-30",
        },
    )
    assert patched.status_code == 200, patched.text
    result = pm.post(
        PROJECTS,
        json=data
        | {
            "contract_revision": 2,
            "starts_on": "2026-10-01",
            "ends_on": "2027-06-30",
        },
    )
    assert result.status_code == 200, result.text
    version = new_budget(pm).json()["id"]
    response = save(
        pm,
        version,
        1,
        allocations=[allocation(2026, REVENUE, "软件", "100.00", [10, 11, 12])],
    )
    assert response.status_code == 200, response.text
    workspace = pm.get(f"{PROJECTS}/1/budgets").json()
    amounts = {
        row["month"]: row["amount"]
        for row in workspace["version"]["lines"]
        if row["category_code"] == REVENUE
    }
    assert amounts == {10: "33.34", 11: "33.33", 12: "33.33"}
    assert workspace["version"]["total_revenue"] == "100.00"
    assert len(workspace["version"]["open_months"]) == 9
    assert "2026-09" not in workspace["version"]["open_months"]
    assert "2027-06" in workspace["version"]["open_months"]
    bad = save(pm, version, 2, lines=[line(2026, 9, REVENUE, "软件", "1.00")])
    assert bad.status_code == 422 and "2026 年 9 月" in bad.json()["message"]
    bad = save(pm, version, 2, lines=[line(2027, 7, REVENUE, "软件", "1.00")])
    assert bad.status_code == 422
    ok = save(pm, version, 2, lines=[line(2027, 2, REVENUE, "软件", "1.00")])
    assert ok.is_success


def test_low_margin_zero_income_and_locked_months(budget_project):
    _admin, pm, _engine, _data = budget_project
    version = new_budget(pm).json()["id"]
    response = save(
        pm,
        version,
        1,
        lines=[
            line(2026, 1, REVENUE, "软件", "100000.00"),
            line(2026, 1, LABOR, "软件", "80001.00"),
            line(2026, 2, LABOR, "软件", "100.00"),
            line(2026, 3, REVENUE, "软件", "100.00"),
            line(2026, 3, LABOR, "软件", "80.00"),
        ],
    )
    assert response.is_success, response.text
    first = confirm(pm, version, 2, year=2026, month=1)
    assert first.status_code == 200, first.text
    january = first.json()["baselines"][0]
    assert january["margin"] == "20.00" and january["low_margin"] is True
    second = confirm(pm, version, 3, year=2026, month=2)
    february = second.json()["baselines"][-1]
    assert february["margin"] is None and february["zero_income_with_cost"] is True
    assert february["low_margin"] is False
    third = confirm(pm, version, 4, year=2026, month=3)
    march = third.json()["baselines"][-1]
    assert march["margin"] == "20.00" and march["low_margin"] is False
    stale = save(pm, version, 2, lines=[line(2026, 1, REVENUE, "软件", "1.00")])
    assert stale.status_code == 409
    locked = save(pm, version, 5, lines=[line(2026, 1, REVENUE, "软件", "1.00")])
    assert locked.status_code == 409 and "2026 年 1 月" in locked.json()["message"]
    locked_allocation = save(
        pm,
        version,
        5,
        allocations=[allocation(2026, REVENUE, "软件", "100.00", [1, 2, 3])],
    )
    assert locked_allocation.status_code == 409


def test_adjustment_versions_and_history(budget_project):
    admin, pm, _engine, _data = budget_project
    version = new_budget(pm).json()["id"]
    initial = save(
        pm,
        version,
        1,
        lines=[
            line(2026, 1, REVENUE, "软件", "100.00"),
            line(2026, 1, LABOR, "软件", "70.00"),
            line(2026, 2, LABOR, "软件", "100.00"),
        ],
    )
    assert initial.is_success, initial.text
    confirmed = confirm(pm, version, 2, year=2026, month=1)
    assert confirmed.status_code == 200, confirmed.text
    forked = save(
        pm,
        version,
        3,
        reason="二月追加投入",
        lines=[line(2026, 2, LABOR, "软件", "200.00")],
    )
    assert forked.status_code == 200, forked.text
    new = forked.json()
    assert new["forked"] is True and new["id"] != version and new["version_no"] == 2
    workspace = pm.get(f"{PROJECTS}/1/budgets").json()
    assert workspace["active_version_id"] == new["id"]
    versions = {item["version_no"]: item for item in workspace["versions"]}
    assert versions[1]["status"] == "历史"
    assert versions[2]["affected_months"] == ["2026-02"]
    assert (versions[2]["before_cost"], versions[2]["after_cost"]) == (
        "100.00",
        "200.00",
    )
    assert versions[2]["reason"] == "二月追加投入"
    assert versions[2]["base_version_id"] == version
    assert len(workspace["baselines"]) == 1
    assert workspace["baselines"][0]["version_id"] == version
    old = pm.get(f"{PROJECTS}/1/budgets?version_id={version}").json()
    assert old["version"]["status"] == "历史"
    assert any(
        row["month"] == 2 and row["amount"] == "100.00"
        for row in old["version"]["lines"]
    )
    locked = save(pm, new["id"], 1, lines=[line(2026, 1, REVENUE, "软件", "1.00")])
    assert locked.status_code == 409
    assert (
        save(pm, version, 3, lines=[line(2026, 2, LABOR, "软件", "300.00")]).status_code
        == 409
    )
    edited = save(pm, new["id"], 1, lines=[line(2026, 2, LABOR, "软件", "250.00")])
    assert edited.is_success, edited.text
    confirmation = confirm(pm, new["id"], 2, year=2026, month=2)
    assert confirmation.status_code == 200, confirmation.text
    assert confirmation.json()["baselines"][-1]["version_id"] == new["id"]
    assert confirm(pm, version, 3, year=2026, month=2).status_code == 409
    explicit = new_budget(pm, kind="调整", reason="后续调整")
    assert explicit.status_code == 200, explicit.text
    workspace = pm.get(f"{PROJECTS}/1/budgets").json()
    assert workspace["active_version_id"] == explicit.json()["id"]
    assert workspace["version"]["kind"] == "调整"
    assert workspace["version"]["affected_months"] == []
    assert admin.get(API + "audit-events?action=budget.adjust").json()["total"] >= 2


def test_idempotency_concurrency_and_audit_rollback(budget_project):
    _admin, pm, engine, _data = budget_project
    submission = str(uuid4())
    payload = {"submission": submission, "kind": "初始", "reason": ""}
    first = pm.post(f"{PROJECTS}/1/budgets", json=payload)
    assert first.status_code == 200, first.text
    again = pm.post(f"{PROJECTS}/1/budgets", json=payload)
    assert again.is_success and again.json()["idempotent"] is True
    assert again.json()["id"] == first.json()["id"]
    changed = pm.post(f"{PROJECTS}/1/budgets", json=payload | {"reason": "其他请求"})
    assert changed.status_code == 409
    version = first.json()["id"]
    key = str(uuid4())
    body = {
        "revision": 1,
        "idempotency_key": key,
        "lines": [
            line(2026, 1, REVENUE, "软件", "100.00"),
            line(2026, 1, LABOR, "软件", "70.00"),
        ],
    }
    saved = pm.patch(f"{BUDGETS}/{version}", json=body)
    assert saved.is_success, saved.text
    assert pm.patch(f"{BUDGETS}/{version}", json=body).json()["idempotent"] is True
    with TestClient(create_app(pm.app.state.settings)) as second_pm:
        assert login(second_pm, "user")
        gate = Barrier(2)
        keys = [str(uuid4()), str(uuid4())]

        def approve(pair):
            client, key = pair
            gate.wait()
            response = confirm(client, version, 2, key=key, year=2026, month=1)
            return client, key, response

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(approve, [(pm, keys[0]), (second_pm, keys[1])]))
        assert sorted(item[2].status_code for item in results) == [200, 409]
        winner_client, winner_key, _winner = next(
            item for item in results if item[2].status_code == 200
        )
        retry = confirm(winner_client, version, 2, key=winner_key, year=2026, month=1)
        assert retry.status_code == 200 and retry.json()["idempotent"] is True
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM monthly_baselines")) == 1
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT reject_budget "
                "CHECK(action<>'budget.confirm') NOT VALID"
            )
        )
    second_version = new_budget(pm, kind="调整", reason="审计回滚测试").json()["id"]
    before = pm.get(f"{PROJECTS}/1/budgets").json()["version"]["revision"]
    failed = confirm(pm, second_version, 1, year=2026, month=2)
    assert failed.status_code == 503
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM monthly_baselines")) == 1
        assert (
            conn.scalar(
                text("SELECT revision FROM budget_versions WHERE id=:id"),
                {"id": second_version},
            )
            == before
        )
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DROP CONSTRAINT reject_budget"))
    retried = confirm(pm, second_version, before, year=2026, month=2)
    assert retried.is_success, retried.text


def test_upgrade_from_0006_keeps_existing_projects(budget_project):
    _admin, pm, engine, _data = budget_project
    config = Config(str(ALEMBIC_INI))
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0006")
        command.upgrade(config, "head")
    assert pm.get(f"{PROJECTS}/1").status_code == 200
    workspace = pm.get(f"{PROJECTS}/1/budgets")
    assert workspace.status_code == 200, workspace.text
    assert workspace.json()["project"]["number"] == "XM-0001"
    assert workspace.json()["versions"] == []
    assert new_budget(pm).is_success


def test_permissions_members_and_handover(budget_project):
    admin, pm, engine, _data = budget_project
    finance_employee = create(
        admin,
        5,
        department=2,
        account={"username": "finance9", "password": PASSWORD},
    )
    assert finance_employee.is_success, finance_employee.text
    finance_id = finance_employee.json()["id"]
    assert assign(admin, ["finance"], target=3).is_success
    new_pm = create(
        admin,
        6,
        position_id=2,
        account={"username": "newpm9", "password": PASSWORD},
    )
    assert new_pm.is_success, new_pm.text
    new_pm_id = new_pm.json()["id"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE accounts SET must_change_password=false "
                "WHERE username IN ('finance9','newpm9')"
            )
        )
    members = pm.patch(
        f"{PROJECTS}/1",
        json={
            "revision": 1,
            "reason": "跨部门协作",
            "member_ids": [finance_id],
        },
    )
    assert members.is_success, members.text
    version = new_budget(pm).json()["id"]
    saved = save(
        pm,
        version,
        1,
        lines=[
            line(2026, 1, REVENUE, "软件", "100.00"),
            line(2026, 1, LABOR, "软件", "70.00"),
        ],
    )
    assert saved.is_success, saved.text

    def client_for(username):
        return TestClient(create_app(pm.app.state.settings))

    with client_for("finance9") as finance, client_for("newpm9") as successor:
        assert login(finance, "finance9")
        assert login(successor, "newpm9")
        body = finance.get(f"{PROJECTS}/1/budgets")
        assert body.status_code == 200, body.text
        data = body.json()
        assert data["project"]["contract"] is None
        assert data["project"]["can_edit"] is True
        assert data["project"]["can_confirm"] is False
        finance_saved = save(
            finance,
            version,
            2,
            lines=[line(2026, 1, LABOR, "软件", "80.00")],
        )
        assert finance_saved.is_success, finance_saved.text
        assert confirm(finance, version, 3, year=2026, month=1).status_code == 403
        gm_view = admin.get(f"{PROJECTS}/1/budgets").json()
        assert gm_view["project"]["contract"]["gross"] == "1060.00"
        assert gm_view["project"]["can_edit"] is False
        assert gm_view["project"]["can_confirm"] is False
        transferred = pm.post(
            f"{PROJECTS}/1/handover",
            json={
                "revision": 2,
                "reason": "负责人交接",
                "lead_id": new_pm_id,
                "keep_previous": False,
            },
        )
        assert transferred.is_success, transferred.text
        assert pm.get(f"{PROJECTS}/1/budgets").status_code == 404
        assert finance.get(f"{PROJECTS}/1/budgets").status_code == 200
        new_view = successor.get(f"{PROJECTS}/1/budgets")
        assert new_view.status_code == 200, new_view.text
        assert new_view.json()["project"]["can_edit"] is True
        assert new_view.json()["project"]["can_confirm"] is True
        edited = save(
            successor,
            version,
            3,
            lines=[line(2026, 1, LABOR, "软件", "90.00")],
        )
        assert edited.is_success, edited.text
        approved = confirm(successor, version, 4, year=2026, month=1)
        assert approved.is_success, approved.text
