from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import text

from tests.test_access import API, assign, login
from tests.test_people import create

pytest_plugins = ["tests.test_people"]
CUSTOMERS = API + "customers"
CONTACTS = API + "contacts"
CONTRACTS = API + "contracts"
DEAL = {
    "customer_id": 1,
    "number": " wood-1 ",
    "starts_on": "2026-12-01",
    "ends_on": "2027-01-01",
    "currency": "CNY",
    "gross": "1060.00",
    "tax_rate": "0.06",
    "tax": "60",
}


@pytest.fixture
def sales(office):
    admin, user, engine = office
    assert admin.get(CUSTOMERS).status_code == 403
    assert create(admin, 1, account_id=2, position_id=2).is_success
    assert create(admin, 2, 2).is_success
    assert assign(admin, ["admin", "gm"], target=1).is_success
    login(user, "user")
    result = user.post(CUSTOMERS, json={"name": "伍德", "owner_id": 1})
    assert result.json() == {"id": 1, "revision": 1}, result.text
    return admin, user, engine


def test_sign_and_validate(sales):
    admin, user, _ = sales
    paths = user.get("/openapi.json").json()["paths"]
    assert "409" in paths[CONTRACTS + "/{id}"]["patch"]["responses"]
    for change in [
        {"currency": "ZZZ"},
        {"gross": "0"},
        {"gross": "1060.001"},
        {"tax": "59.99"},
        {"tax_rate": "1.01"},
        {"tax": "-1"},
        {"gross": 1060},
        {"starts_on": "2027-01-02"},
        {"ends_on": "2026-02-29"},
        {"number": " "},
    ]:
        assert user.post(CONTRACTS, json=DEAL | change).status_code == 422, change
    assert user.post(CONTRACTS, json=DEAL).is_success
    assert admin.post(CONTRACTS, json=DEAL | {"number": "WOOD-1"}).status_code == 409
    item = user.get(CONTRACTS + "?q=wood").json()["items"][0]
    assert item["tax"] == "60.00" and item["number"] == "WOOD-1"
    path = CONTRACTS + "/1"
    for patch in [
        {"ends_on": "2026-11-30"},
        {"gross": "100"},
        {"tax": None},
        {"customer_id": 2},
        {},
    ]:
        assert user.patch(path, json={"revision": 1, **patch}).status_code == 422
    assert user.patch(
        path,
        json={
            "revision": 1,
            "gross": "0.03",
            "tax_rate": "1",
            "tax": "0.02",
            "ends_on": DEAL["starts_on"],
        },
    ).is_success
    assert user.get(path).json()["tax"] == "0.02"


def test_transfer_and_scope(sales):
    admin, user, _ = sales
    path = CUSTOMERS + "/1"
    assert user.patch(path, json={"revision": 1, "name": "新客户"}).is_success
    contact = {"customer_id": 1, "name": "张三", "channel": "123456"}
    assert user.post(CONTACTS, json=contact).is_success
    edit = {"revision": 1, "name": "李四", "channel": "456"}
    assert user.patch(CONTACTS + "/1", json=edit).is_success
    assert user.post(CONTRACTS, json=DEAL).is_success
    transfer = {"revision": 2, "owner_id": 2}
    assert user.post(path + "/handover", json=transfer).status_code == 404
    assert admin.post(path + "/handover", json=transfer).is_success
    assert admin.post(path + "/handover", json=transfer).status_code == 409
    assert admin.get(path + "/handovers").json()[0]["previous_id"] == 1
    assert admin.get(CONTACTS + "?customer_id=1").json()[0]["name"] == "李四"
    for url in [
        path,
        path + "/handovers",
        CONTACTS + "?customer_id=1",
        CONTRACTS + "/1",
        CONTRACTS + "/1/history",
        CONTRACTS + "?customer_id=1",
    ]:
        assert user.get(url).status_code == 404
    for url in [CUSTOMERS, CONTRACTS]:
        assert user.get(url).json()["total"] == 0
    assert user.post(CONTRACTS, json=DEAL).status_code == 404
    assert (
        user.patch(
            CONTRACTS + "/1", json={"revision": 1, "currency": "USD"}
        ).status_code
        == 404
    )
    assert user.patch(CONTACTS + "/1", json=edit).status_code == 404
    event = admin.get(API + "audit-events?action=customer.transfer").json()["items"][0]
    assert event["before"] == {"owner_id": ["1"]} and event["after"] == {
        "owner_id": ["2"]
    }
    assert event["actor_id"] == 1 and event["request_id"]
    assert "123456" not in admin.get(API + "audit-events").text


def test_contract_numbers(sales):
    admin, user, engine = sales
    automatic = {k: v for k, v in DEAL.items() if k != "number"}
    for number in ("HT-9", "HT-2", "ZZ-2026"):
        assert admin.post(CONTRACTS, json=DEAL | {"number": number}).is_success
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT reject CHECK (action <> 'contract.create') NOT VALID"
            )
        )
    assert user.post(CONTRACTS, json=automatic).status_code == 503
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE audit_events DROP CONSTRAINT reject"))
    gate = Barrier(2)

    def sign(client):
        gate.wait()
        return client.post(CONTRACTS, json=automatic).json()["number"]

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(sign, [admin, user])) == ["HT-0010", "HT-0011"]
    assert [item["number"] for item in user.get(CONTRACTS).json()["items"]] == [
        "HT-2",
        "HT-9",
        "HT-0010",
        "HT-0011",
        "ZZ-2026",
    ]
    assert (
        user.get(CONTRACTS + "?page=2&page_size=2").json()["items"][0]["number"]
        == "HT-0010"
    )


def test_amendment_race_and_rollback(sales):
    admin, user, engine = sales
    gate = Barrier(2)

    def sign(client):
        gate.wait()
        return client.post(CONTRACTS, json=DEAL).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(sign, [user, admin])) == [200, 409]
    path = CONTRACTS + "/" + str(user.get(CONTRACTS).json()["items"][0]["id"])

    def edit(client):
        gate.wait()
        return client.patch(
            path, json={"revision": 1, "gross": "2120", "tax": "120"}
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(edit, [user, admin])) == [200, 409]
    with engine.begin() as conn:
        conn.execute(
            text(
                "ALTER TABLE audit_events ADD CONSTRAINT reject CHECK (action <> 'contract.revise') NOT VALID"
            )
        )
    assert user.patch(path, json={"revision": 2, "currency": "EUR"}).status_code == 503
    assert user.get(path).json()["currency"] == "CNY"
    versions = user.get(path + "/history").json()
    assert [v["snapshot"]["gross"] for v in versions] == ["2120.00", "1060.00"]
    events = admin.get(API + "audit-events?action=contract.revise").json()
    assert (
        events["total"] == 1
        and events["items"][0]["actor_id"] == versions[0]["actor_id"]
    )
