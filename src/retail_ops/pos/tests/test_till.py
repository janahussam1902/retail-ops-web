"""Cash movements, card references, sale lists and printed receipts."""
from datetime import UTC, datetime, timedelta

import pytest

from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.fiscal.models import PosDevice
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService
from retail_ops.pos.shifts import ShiftService


@pytest.fixture()
def shift(client, operator_headers, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 10, None, None, "t"
        )
    body = {"location_id": seeded["branch_id"], "opening_float_minor": 1000}
    return client.post("/api/v1/pos/shifts", json=body, headers=operator_headers).json()["id"]


@pytest.fixture()
def other_sale(seeded, shift):
    """A sale in a branch the operator cannot reach."""
    with session_scope() as session:
        other = CatalogService(session).create_location("B2", "Branch 2", "branch").id
        InventoryService(session).receive(other, seeded["product_id"], 5, None, None, "t")
        pos = PosService(session)
        opened = pos.open_shift(other, "c@example.com", 0).id
        lines = [{"product_id": seeded["product_id"], "quantity": 1}]
        cash = [{"method": "cash", "amount_minor": 500}]
        sale = pos.create_sale(opened, lines, cash, "c@example.com")
        return {"id": sale.id, "shift": opened, "location": other, "reference": sale.reference}


def sell(client, headers, seeded, shift, payment, reference="s1"):
    body = {
        "shift_id": shift,
        "client_reference": reference,
        "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        "payments": [{"amount_minor": 500, **payment}],
    }
    return client.post("/api/v1/pos/sales", json=body, headers=headers)


def move_drawer_cash(client, headers, shift, direction, amount, reference):
    body = {
        "direction": direction,
        "amount_minor": amount,
        "reason": "petty cash",
        "client_reference": reference,
    }
    return client.post(f"/api/v1/pos/shifts/{shift}/cash", json=body, headers=headers)


def test_cash_in_and_out(client, operator_headers, shift):
    assert move_drawer_cash(client, operator_headers, shift, "in", 500, "a").status_code == 201
    out = move_drawer_cash(client, operator_headers, shift, "out", 300, "b")
    assert out.json()["amount_minor"] == -300
    again = move_drawer_cash(client, operator_headers, shift, "out", 300, "b")
    assert again.json()["id"] == out.json()["id"]
    assert move_drawer_cash(client, operator_headers, shift, "out", 400, "b").status_code == 409
    closed = client.post(
        f"/api/v1/pos/shifts/{shift}/close",
        json={"closing_count_minor": 1200},
        headers=operator_headers,
    ).json()
    assert (closed["cash_in_minor"], closed["cash_out_minor"]) == (500, 300)
    assert (closed["expected_cash_minor"], closed["variance_minor"]) == (1200, 0)
    assert move_drawer_cash(client, operator_headers, shift, "out", 100, "c").status_code == 409
    assert move_drawer_cash(client, operator_headers, shift, "out", 300, "b").status_code == 201


def test_cash_in_another_drawer(client, operator_headers, viewer_headers, seeded, other_sale):
    for headers in (viewer_headers, operator_headers):
        refused = move_drawer_cash(client, headers, other_sale["shift"], "out", 1, "a")
        assert refused.status_code == 403
    with session_scope() as session:
        colleague = ShiftService(session).open_shift(seeded["branch_id"], "c@example.com", 0).id
    assert move_drawer_cash(client, operator_headers, colleague, "out", 1, "a").status_code == 403


def test_terminal_reference(client, operator_headers, seeded, shift):
    card = {"method": "card", "terminal_reference": "RRN-1"}
    sale = sell(client, operator_headers, seeded, shift, card)
    assert sale.json()["payments"][0]["terminal_reference"] == "RRN-1"
    assert sell(client, operator_headers, seeded, shift, card).status_code == 200
    other = {**card, "terminal_reference": "RRN-2"}
    assert sell(client, operator_headers, seeded, shift, other).status_code == 409
    cash = {**card, "method": "cash"}
    assert sell(client, operator_headers, seeded, shift, cash, "s2").status_code == 422


def test_sale_list(client, operator_headers, seeded, shift, other_sale):
    for reference in ("s1", "s2"):
        sell(client, operator_headers, seeded, shift, {"method": "cash"}, reference)

    def found(status=200, **params):
        response = client.get("/api/v1/pos/sales", params=params, headers=operator_headers)
        assert response.status_code == status
        return [row["client_reference"] for row in response.json()] if status == 200 else None

    assert found() == ["s2", "s1"]
    assert found(reference="B1-000001") == ["s1"]
    assert found(reference=other_sale["reference"]) == []
    assert found(shift_id=other_sale["shift"]) == []
    assert found(limit=1) == ["s2"]
    soon = datetime.now(UTC) + timedelta(hours=1)
    assert found(since=soon.isoformat()) == []
    assert found(since=(soon - timedelta(hours=2)).isoformat()) == ["s2", "s1"]
    found(403, location_id=other_sale["location"])
    found(422, since="2026-12-14T00:00:00")


def test_printed_receipt(client, operator_headers, seeded, shift, other_sale):
    sale = sell(client, operator_headers, seeded, shift, {"method": "cash"}).json()["id"]
    path = "/api/v1/pos/sales/{}/receipt"
    assert client.get(path.format(sale), headers=operator_headers).status_code == 404
    with session_scope() as session:
        session.add(PosDevice(location_id=seeded["branch_id"], serial_number="POS-1"))
    sale = sell(client, operator_headers, seeded, shift, {"method": "cash"}, "s2").json()["id"]
    printed = client.get(path.format(sale), params={"reprint": True}, headers=operator_headers)
    assert "Water 1.5 L" in printed.text
    assert "REPRINT" in printed.text
    for end in ("receipt", "returns"):
        hidden = client.get(
            f"/api/v1/pos/sales/{other_sale['id']}/{end}", headers=operator_headers
        )
        assert hidden.status_code == 403


def test_each_till_uses_its_device(client, operator_headers, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 10, None, None, "t"
        )
        devices = [
            PosDevice(location_id=seeded["branch_id"], serial_number=f"POS-{n}") for n in (1, 2)
        ]
        session.add_all(devices)
        session.flush()
        second = devices[1].id
    body = {"location_id": seeded["branch_id"], "device_id": second}
    opened = client.post("/api/v1/pos/shifts", json=body, headers=operator_headers).json()
    sale = sell(client, operator_headers, seeded, opened["id"], {"method": "cash"}).json()["id"]
    printed = client.get(f"/api/v1/pos/sales/{sale}/receipt", headers=operator_headers)
    assert "Device POS-2" in printed.text


def test_device_must_belong_to_the_branch(client, operator_headers, seeded, other_sale):
    with session_scope() as session:
        device = PosDevice(location_id=other_sale["location"], serial_number="POS-9")
        session.add(device)
        session.flush()
        device_id = device.id
    body = {"location_id": seeded["branch_id"], "device_id": device_id}
    response = client.post("/api/v1/pos/shifts", json=body, headers=operator_headers)
    assert response.status_code == 422


def test_close_with_more_than_a_million_pounds(client, operator_headers, shift):
    path = f"/api/v1/pos/shifts/{shift}/close"
    body = {"closing_count_minor": 120_000_000}
    closed = client.post(path, json=body, headers=operator_headers)
    assert closed.json()["shift"]["closing_count_minor"] == 120_000_000


def test_retry_with_another_buyer(client, operator_headers, seeded, shift):
    with session_scope() as session:
        session.add(PosDevice(location_id=seeded["branch_id"], serial_number="POS-1"))
    body = {
        "shift_id": shift,
        "client_reference": "s1",
        "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        "payments": [{"method": "cash", "amount_minor": 500}],
    }
    company = {"type": "B", "id": "123456789", "name": "Company"}

    def send(**values):
        sent = {**body, **values}
        return client.post("/api/v1/pos/sales", json=sent, headers=operator_headers).status_code

    assert [send(), send(), send(buyer={"type": "P"}), send(buyer=company)] == [201, 200, 200, 409]


def test_till_devices(client, operator_headers, viewer_headers, seeded, other_sale):
    mine, other = seeded["branch_id"], other_sale["location"]
    with session_scope() as session:
        session.add_all(
            [
                PosDevice(location_id=mine, serial_number="POS-1"),
                PosDevice(location_id=mine, serial_number="POS-2", status="retired"),
                PosDevice(location_id=other, serial_number="POS-9"),
            ]
        )

    def devices(location, headers):
        return client.get("/api/v1/pos/devices", params={"location_id": location}, headers=headers)

    assert [row["serial_number"] for row in devices(mine, operator_headers).json()] == ["POS-1"]
    assert devices(other, operator_headers).status_code == 403
    assert devices(mine, viewer_headers).status_code == 403
