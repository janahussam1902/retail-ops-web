import pytest

from conftest import ADMIN
from retail_ops.core.db import session_scope
from retail_ops.identity.service import AuthService
from retail_ops.inventory.service import InventoryService

SALES = "/api/v1/pos/sales"


@pytest.fixture()
def till(client, operator_headers, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 50, None, None, "t"
        )
        AuthService(session).set_locations("operator@example.com", [seeded["branch_id"]])

    class Till:
        def open(self, headers=operator_headers):
            body = {"location_id": seeded["branch_id"], "opening_float_minor": 0}
            return client.post("/api/v1/pos/shifts", json=body, headers=headers).json()["id"]

        def close(self, shift, count=0):
            return client.post(
                f"/api/v1/pos/shifts/{shift}/close",
                json={"closing_count_minor": count},
                headers=operator_headers,
            )

        def sell(self, shift, quantity=1, headers=operator_headers, **values):
            body = {
                "shift_id": shift,
                "client_reference": "0001",
                "lines": [{"product_id": seeded["product_id"], "quantity": quantity}],
                "payments": [{"method": "cash", "amount_minor": 500 * quantity}],
                **values,
            }
            return client.post(SALES, json=body, headers=headers)

    return Till()


def test_reference_with_another_basket(till):
    shift = till.open()
    assert till.sell(shift).status_code == 201
    assert till.sell(shift, quantity=20).status_code == 409
    card = [{"method": "card", "amount_minor": 500}]
    assert till.sell(shift, payments=card).status_code == 409


def test_reference_used_by_another_cashier(till, admin_headers):
    assert till.sell(till.open()).status_code == 201
    other = till.open(admin_headers)
    assert till.sell(other, headers=admin_headers).status_code == 409


def test_retry_in_the_next_shift(till):
    shift = till.open()
    first = till.sell(shift)
    till.close(shift)
    again = till.sell(till.open())
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"]


def test_cashier_who_left_the_branch(till):
    shift = till.open()
    till.sell(shift)
    with session_scope() as session:
        AuthService(session).set_locations("operator@example.com", [])
    assert till.sell(shift).status_code == 403
    assert till.close(shift).status_code == 403


def test_payment_limits(till):
    shift = till.open()
    short = [{"method": "cash", "amount_minor": 499}]
    assert till.sell(shift, payments=short).status_code == 422
    over = [{"method": "card", "amount_minor": 501}]
    assert till.sell(shift, payments=over).status_code == 422


def test_shortage_is_kept_for_the_admin(client, till, admin_headers, operator_headers):
    shift = till.open()
    till.sell(shift, quantity=2)
    till.sell(
        shift, client_reference="0002", payments=[{"method": "card", "amount_minor": 500}]
    )
    till.close(shift, count=700)
    open_shift = till.open()

    path = "/api/v1/pos/shifts"
    assert client.get(path, headers=operator_headers).status_code == 403
    rows = client.get(path, headers=admin_headers).json()
    assert [row["id"] for row in rows] == [open_shift, shift]
    assert (rows[1]["expected_cash_minor"], rows[1]["variance_minor"]) == (1000, -300)
    assert rows[0]["variance_minor"] is None

    closed = client.get(path, params={"status": "closed"}, headers=admin_headers).json()
    assert [row["id"] for row in closed] == [shift]
    elsewhere = client.get(path, params={"location_id": 999}, headers=admin_headers).json()
    assert elsewhere == []
    assert ADMIN[0] not in str(rows)


def test_manual_issue_does_not_look_like_a_sale(client, till, operator_headers, seeded):
    reference = till.sell(till.open()).json()["reference"]
    client.post(
        "/api/v1/stock/issues",
        json={
            "location_id": seeded["branch_id"],
            "product_id": seeded["product_id"],
            "quantity": 4,
            "client_reference": "x",
            "reference": reference,
            "note": "pos sale",
        },
        headers=operator_headers,
    )
    rows = client.get("/api/v1/stock/movements", headers=operator_headers).json()
    assert [row["reason"] for row in rows] == ["issue", "sale", "receipt"]
