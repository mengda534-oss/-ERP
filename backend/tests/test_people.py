from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from tests.test_access import API, PASSWORD, assign, login

pytest_plugins = ["tests.test_access"]

CHANGE = {"revision": 1, "reason": "岗位调整"}
STAFF = API + "employees"
ORG = API + "organization"


@pytest.fixture
def office(users):
    admin, user, engine = users
    for kind, values in [
        ("companies", {"name": "伍德"}),
        ("branches", {"name": "华南"}),
        ("departments", {"name": "研发"}),
        ("departments", {"name": "交付", "branch_id": 1}),
        ("positions", {"name": "工程师", "role": "employee"}),
        ("positions", {"name": "经理", "role": "pm"}),
    ]:
        response = admin.post(ORG + "/" + kind, json=values)
        assert response.status_code == 200, response.text
    assert len(admin.get(ORG).json()["departments"]) == 2
    return admin, user, engine


def create(admin, n, department=1, **extra):
    return admin.post(
        STAFF,
        json={
            "number": f"E{n}",
            "name": f"同事{n}",
            "department_id": department,
            "position_id": 1,
            **extra,
        },
    )


def test_contract_and_rollback(office):
    admin, _, engine = office
    paths = admin.get("/openapi.json").json()["paths"]
    assert "409" in paths[STAFF + "/{id}"]["patch"]["responses"]
    assert "422" in paths[API + "accounts/{id}/reset-password"]["post"]["responses"]
    assert create(admin, 1, manager_id=1).status_code == 422
    employee_id = create(admin, 2).json()["id"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT reject CHECK (action <> 'employee.update') NOT VALID"
            )
        )
    path = f"{STAFF}/{employee_id}"
    response = admin.patch(
        path,
        json=dict(
            CHANGE, department_id=2, account={"username": "new", "password": PASSWORD}
        ),
    )
    assert response.status_code == 503
    assert admin.get(path).json()["department_id"] == 1
    assert len(admin.get(path + "/history").json()) == 1
    assert admin.get(API + "accounts").json()["total"] == 2
    assert admin.get(API + "audit-events?action=account.create").json()["total"] == 0


def test_team_and_history(office):
    admin, user, _ = office
    assert admin.post(ORG + "/companies", json={"name": "第二家"}).status_code == 409
    assert (
        admin.post(
            ORG + "/positions", json={"name": "提权", "role": "admin"}
        ).status_code
        == 422
    )
    assert create(admin, 1, account_id=2, position_id=2).status_code == 200
    assert create(admin, 2).status_code == 200
    assert create(admin, 3, 2, manager_id=1).status_code == 200
    assert create(admin, 4, 2, manager_id=3).status_code == 200
    assert create(admin, 5, 2).status_code == 200
    assert create(admin, 6, account_id=2).status_code == 409
    assert create(admin, 1).status_code == 409
    assert login(user, "user")["roles"] == {"pm": "项目经理"}
    assert user.get(ORG).status_code == 403
    assert create(user, 7).status_code == 403
    assert user.get(STAFF + "/1/history").status_code == 403
    assert user.get(STAFF + "/5").status_code == 404
    assert user.get(STAFF + "?page_size=1").json()["total"] == 4
    assert user.get(STAFF + "?q=E5").json()["total"] == 0
    assert "username" not in user.get(STAFF + "/1").json()
    for manager in [1, 4]:
        assert (
            admin.patch(STAFF + "/1", json=dict(CHANGE, manager_id=manager)).status_code
            == 422
        )
    assert (
        admin.patch(STAFF + "/2", json=dict(CHANGE, department_id=2)).status_code == 200
    )
    assert user.get(STAFF + "/2").status_code == 404
    assert (
        admin.patch(ORG + "/departments/1", json=dict(CHANGE, name="产品")).status_code
        == 200
    )
    assert [row["department"] for row in admin.get(STAFF + "/2/history").json()] == [
        "华南 / 交付",
        "研发",
    ]
    assert assign(admin, ["finance"]).status_code == 200
    assert (
        admin.patch(STAFF + "/1", json=dict(CHANGE, position_id=1)).status_code == 200
    )
    assert (
        admin.patch(STAFF + "/1", json=dict(CHANGE, position_id=2)).status_code == 409
    )
    assert user.get(STAFF).json()["total"] == 1
    assert set(user.get(API + "auth/me").json()["roles"]) == {"employee", "finance"}
    events = admin.get(API + "audit-events?action=employee.update").json()["items"]
    assert events[0]["before"]["roles"] == ["pm"]
    assert "同事" not in str(events)


def test_accounts(office):
    admin, user, engine = office
    assert admin.post(API + "accounts/1/disable", json=CHANGE).status_code == 409
    assert create(admin, 1, account_id=1).status_code == 200
    assert (
        create(
            admin, 1, account={"username": "rollback", "password": PASSWORD}
        ).status_code
        == 409
    )
    assert admin.get(API + "accounts").json()["total"] == 2
    employee_id = create(admin, 2).json()["id"]
    assert (
        admin.patch(
            f"{STAFF}/{employee_id}", json=dict(CHANGE, account_id=2)
        ).status_code
        == 200
    )
    assert login(user, "user")["roles"] == {"employee": "普通员工"}
    url = API + "accounts/2/"
    assert user.post(url + "disable", json=CHANGE).status_code == 403
    assert (
        admin.post(
            url + "reset-password", json=dict(CHANGE, password=PASSWORD + "new")
        ).status_code
        == 200
    )
    assert user.get(API + "auth/me").status_code == 401
    assert (
        user.post(
            API + "auth/login", json={"username": "user", "password": PASSWORD}
        ).status_code
        == 401
    )
    assert user.post(
        API + "auth/login", json={"username": "user", "password": PASSWORD + "new"}
    ).json()["must_change_password"]
    assert user.get(STAFF).status_code == 403
    assert admin.post(url + "disable", json=CHANGE).status_code == 409
    assert admin.post(url + "disable", json=dict(CHANGE, revision=2)).status_code == 200
    assert user.get(API + "auth/me").status_code == 401
    assert PASSWORD not in admin.get(API + "audit-events").text
    with engine.connect() as conn:
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM sessions WHERE account_id=2 AND revoked_at IS NULL"
                )
            )
            == 0
        )


def test_employee_numbers(office):
    admin, user, _ = office
    assert assign(admin, ["admin"]).is_success
    login(user, "user")
    assert create(admin, 1, number="E10").is_success
    assert create(admin, 2, number="E2").is_success
    assert create(admin, 3, number="009").is_success
    person = {"name": "同事", "department_id": 1, "position_id": 1}
    assert admin.post(STAFF, json=person | {"department_id": 999}).status_code == 422
    with ThreadPoolExecutor(2) as pool:
        calls = [
            pool.submit(client.post, STAFF, json=person | {"name": name})
            for client, name in [(admin, "甲"), (user, "乙")]
        ]
        assert sorted(call.result().json()["number"] for call in calls) == [
            "010",
            "011",
        ]
    assert [row["number"] for row in admin.get(STAFF).json()["items"]] == [
        "009",
        "010",
        "011",
        "E2",
        "E10",
    ]
    assert [row["label"].split()[0] for row in admin.get(ORG).json()["managers"]] == [
        "009",
        "010",
        "011",
        "E2",
        "E10",
    ]
    assert create(admin, 4, number="999").is_success
    assert admin.post(STAFF, json=person).json()["number"] == "1000"


def test_opposite_reporting_changes(office):
    admin, user, _ = office
    assert assign(admin, ["admin"]).status_code == 200
    login(user, "user")
    assert create(admin, 1).status_code == 200
    assert create(admin, 2).status_code == 200
    with ThreadPoolExecutor(2) as pool:
        calls = [
            pool.submit(
                client.patch, STAFF + f"/{n}", json=dict(CHANGE, manager_id=3 - n)
            )
            for n, client in enumerate((admin, user), 1)
        ]
        assert sorted(c.result().status_code for c in calls) == [200, 422]
