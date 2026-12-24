from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.database import ALEMBIC_INI
from tests.test_access import API, assign
from tests.test_customers import CONTRACTS, DEAL
from tests.test_people import create

pytest_plugins = ["tests.test_customers", "tests.test_people"]
PROJECTS = API + "projects"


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


def test_validation_and_templates(setup_project):
    admin, pm, _engine, data = setup_project
    paths = pm.get("/openapi.json").json()["paths"]
    assert "409" in paths[PROJECTS + "/{id}/handover"]["post"]["responses"]
    for patch in [
        {"customer_id": 2},
        {"starts_on": "2027-03-01"},
        {"ends_on": "2027-02-29"},
        {"lead_id": 2},
        {"member_ids": [2]},
        {"member_ids": [1]},
        {"member_ids": [3, 3]},
        {"hours": "-1"},
        {"threshold": "100.01"},
        {"template_id": 99},
    ]:
        assert pm.post(PROJECTS, json=data | patch).status_code == 422, patch
    assert pm.post(PROJECTS, json=data | {"contract_revision": 2}).status_code == 409
    assert pm.post(PROJECTS, json=data | {"threshold": 19}).status_code == 403
    templates = API + "stage-templates"
    body = {"name": "试点", "stages": ["上线", "复盘"]}
    assert pm.post(templates, json=body).status_code == 403
    template = admin.post(templates, json=body).json()
    assert pm.post(PROJECTS, json=data | {"template_id": template["id"]}).is_success
    path = PROJECTS + "/1"
    item = pm.get(path).json()
    assert item["number"] == "XM-0001" and item["status"] == "待编预算"
    assert item["contract"]["gross"] == "1060.00"
    assert [r["name"] for r in item["stages"]] == body["stages"]
    assert pm.get(PROJECTS + "?kind=软件定制&q=伍德").json()["total"] == 1
    assert admin.patch(
        path, json={"revision": 1, "reason": "试点调整", "threshold": "18.25"}
    ).is_success
    assert pm.get(path).json()["history"][1]["snapshot"]["threshold"] == "20.00"
    assert admin.post(
        API + "customers/1/handover", json={"revision": 1, "owner_id": 2}
    ).is_success
    assert pm.get(path).json()["contract"] is None
    assert pm.post(PROJECTS, json=data).status_code == 404


def test_members_and_handover(setup_project):
    admin, pm, _engine, data = setup_project
    assert assign(admin, ["employee"]).is_success
    assert pm.post(PROJECTS, json=data).is_success
    path = PROJECTS + "/1"

    def change(revision, **values):
        return pm.patch(
            path, json={"revision": revision, "reason": "交付调整", **values}
        )

    stage = pm.get(path).json()["stages"][0]
    stage.pop("owner")
    milestone = {
        "stage_id": stage["id"],
        "name": "需求评审",
        "owner_id": 1,
        "due_on": stage["ends_on"],
    }
    assert change(1, milestone=milestone | {"due_on": "2027-02-28"}).status_code == 422
    assert change(1, milestone=milestone).is_success
    assert change(2, stage=stage | {"done": True}).status_code == 422
    assert change(2, milestone=milestone | {"id": 999, "done": True}).status_code == 404
    milestone = pm.get(path).json()["milestones"][0]
    milestone.pop("owner")
    assert change(2, milestone=milestone | {"done": True}).is_success
    assert change(3, stage=stage | {"done": True}).is_success
    assert change(4, stage=stage).status_code == 409
    transfer = {
        "revision": 4,
        "reason": "临时支援",
        "lead_id": 3,
        "keep_previous": True,
    }
    assert pm.post(path + "/handover", json=transfer).is_success
    assert pm.get(path).json()["members"][0]["id"] == 1
    assert change(5, name="越权").status_code == 403
    assert (
        admin.patch(
            path, json={"revision": 5, "reason": "移除", "member_ids": []}
        ).status_code
        == 422
    )
    assert admin.post(
        path + "/handover",
        json=transfer | {"lead_id": 1, "revision": 5, "keep_previous": False},
    ).is_success
    assert pm.post(
        path + "/handover", json=transfer | {"revision": 6, "keep_previous": False}
    ).is_success
    assert pm.get(path).status_code == 404
    assert pm.get(PROJECTS).json()["total"] == 0
    item = admin.get(path).json()
    assert [s["owner_id"] for s in item["stages"]] == [1, 3, 3, 3]
    assert item["milestones"][0]["owner_id"] == 1
    assert item["history"][0]["transferred"] == 3
    assert item["history"][0]["actor_id"] == 2
    assert len(item["history"]) == 7
    assert admin.get(API + "audit-events?action=project.handover").json()["total"] == 3


def test_cross_department(setup_project):
    admin, pm, _engine, data = setup_project
    assert assign(admin, ["employee"]).is_success
    assert admin.patch(
        API + "employees/1",
        json={
            "revision": 1,
            "reason": "岗位调整",
            "position_id": 1,
            "department_id": 2,
        },
    ).is_success
    result = admin.post(PROJECTS, json=data | {"lead_id": 3, "member_ids": [1]})
    assert result.is_success, result.text
    path = PROJECTS + "/1"
    item = pm.get(path).json()
    assert item["contract"] is None and "1060" not in str(item["history"])
    stage = item["stages"][0]
    stage.pop("owner")
    stage["owner_id"] = 1
    assert admin.patch(
        path, json={"revision": 1, "reason": "跨部门协作", "stage": stage}
    ).is_success
    assert pm.patch(
        path, json={"revision": 2, "reason": "交付", "stage": stage | {"done": True}}
    ).is_success
    assert admin.patch(
        path, json={"revision": 3, "reason": "结束协作", "member_ids": []}
    ).is_success
    assert pm.get(path).status_code == 404
    assert pm.get(PROJECTS).json()["total"] == 0


def test_numbers_and_conflicts(setup_project):
    admin, pm, engine, data = setup_project
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT reject CHECK(action<>'project.create') NOT VALID"
            )
        )
    assert pm.post(PROJECTS, json=data).status_code == 503
    with engine.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM project_history")) == 0
        conn.execute(text("ALTER TABLE audit_events DROP CONSTRAINT reject"))
    result = pm.post(PROJECTS, json=data).json()
    assert result["number"] == "XM-0001"
    assert pm.post(PROJECTS, json=data).json() == result
    assert pm.post(PROJECTS, json=data | {"name": "不同内容"}).status_code == 409
    with engine.begin() as conn:
        conn.execute(text("UPDATE projects SET number='XM-9'"))
    gate = Barrier(2)

    def start(client):
        gate.wait()
        return client.post(PROJECTS, json=data | {"submission": str(uuid4())}).json()[
            "number"
        ]

    def edit(client):
        gate.wait()
        return client.patch(
            PROJECTS + f"/{result['id']}",
            json={"revision": 1, "reason": "并发", "threshold": 18}
            if client is admin
            else {"revision": 1, "reason": "更名", "name": "交付"},
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(start, [admin, pm])) == ["XM-0010", "XM-0011"]
        assert sorted(pool.map(edit, [admin, pm])) == [200, 409]
    assert (
        pm.get(PROJECTS + "?page_size=1&page=2").json()["items"][0]["number"]
        == "XM-0010"
    )


def test_upgrade_with_contract(setup_project):
    _admin, pm, engine, data = setup_project
    cfg = Config(str(ALEMBIC_INI))
    with engine.connect() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "0005")
        command.upgrade(cfg, "head")
    assert pm.get(CONTRACTS + "/1").json()["number"] == "WOOD-1"
    assert pm.post(PROJECTS, json=data).is_success
