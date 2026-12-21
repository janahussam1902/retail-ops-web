import pytest

from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.identity.service import AuthService
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService
from retail_ops.purchasing.service import PurchasingService
from retail_ops.transfers.service import TransferService

OPERATOR = "operator@example.com"
VIEWER = "viewer@example.com"


@pytest.fixture()
def other_branch(seeded):
    product_id = seeded["product_id"]
    with session_scope() as session:
        auth = AuthService(session)
        for email in (OPERATOR, VIEWER):
            auth.set_locations(email, [seeded["branch_id"]])
        branch = CatalogService(session).create_location("B2", "Branch 2", "branch")
        InventoryService(session).receive(branch.id, product_id, 20, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(branch.id, "b2@example.com", 0)
        sale = pos.create_sale(
            shift.id,
            [{"product_id": product_id, "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "b2@example.com",
        )
        purchasing = PurchasingService(session)
        supplier = purchasing.create_supplier("SUP-1", "Delta Foods", None)
        order = purchasing.create_order(
            supplier.id,
            branch.id,
            [{"product_id": product_id, "quantity": 5, "unit_cost_minor": 250}],
            "t",
        )
        transfer = TransferService(session).create(
            branch.id, seeded["warehouse_id"], [{"product_id": product_id, "quantity": 1}], "t"
        )
        return {
            "id": branch.id,
            "shift": shift.id,
            "sale": sale.id,
            "order": order.id,
            "order_line": order.lines[0].id,
            "supplier": supplier.id,
            "transfer": transfer.id,
        }


def test_cannot_read_other_branch(client, operator_headers, viewer_headers, other_branch):
    paths = [
        f"/api/v1/stock?location_id={other_branch['id']}",
        f"/api/v1/stock/movements?location_id={other_branch['id']}",
        f"/api/v1/pos/sales/{other_branch['sale']}",
        f"/api/v1/purchasing/orders/{other_branch['order']}",
        f"/api/v1/transfers/{other_branch['transfer']}",
        f"/api/v1/reports/sales/daily?location_id={other_branch['id']}",
    ]
    for headers in (operator_headers, viewer_headers):
        for path in paths:
            assert client.get(path, headers=headers).status_code == 403, path


def test_lists_skip_other_branch(client, operator_headers, other_branch):
    def get(path):
        response = client.get(path, headers=operator_headers)
        assert response.status_code == 200, response.text
        return response.json()

    assert get("/api/v1/stock") == []
    assert get("/api/v1/stock/movements") == []
    assert get("/api/v1/purchasing/orders") == []
    assert get("/api/v1/transfers") == []
    report = get("/api/v1/reports/sales/daily")
    assert [row["location_code"] for row in report["locations"]] == ["B1"]
    assert report["gross_minor"] == 0


def test_cannot_write_to_other_branch(client, operator_headers, seeded, other_branch):
    branch = other_branch["id"]
    product = seeded["product_id"]
    order = f"/api/v1/purchasing/orders/{other_branch['order']}"
    transfer = f"/api/v1/transfers/{other_branch['transfer']}"
    move = {
        "location_id": branch,
        "product_id": product,
        "quantity": 1,
        "client_reference": "move-1",
        "note": "stock count",
    }
    calls = [
        ("/api/v1/stock/receipts", move),
        ("/api/v1/stock/issues", move),
        ("/api/v1/pos/shifts", {"location_id": branch, "opening_float_minor": 0}),
        (
            "/api/v1/purchasing/orders",
            {
                "supplier_id": other_branch["supplier"],
                "location_id": branch,
                "lines": [{"product_id": product, "quantity": 1, "unit_cost_minor": 1}],
            },
        ),
        (
            f"{order}/receipts",
            {"client_reference": "gr-1", "lines": [{"order_line_id": other_branch["order_line"], "quantity": 1}]},
        ),
        (f"{order}/cancel", None),
        (
            "/api/v1/transfers",
            {
                "from_location_id": branch,
                "to_location_id": seeded["warehouse_id"],
                "lines": [{"product_id": product, "quantity": 1}],
            },
        ),
        (f"{transfer}/dispatch", None),
        (f"{transfer}/receive", None),
        (f"{transfer}/cancel", None),
    ]
    sale = {
        "shift_id": other_branch["shift"],
        "lines": [{"product_id": product, "quantity": 1}],
        "payments": [{"method": "cash", "amount_minor": 500}],
    }
    shift = f"/api/v1/pos/shifts/{other_branch['shift']}"
    calls.append(("/api/v1/pos/sales", sale))
    calls.append((f"{shift}/close", {"closing_count_minor": 0}))
    for path, body in calls:
        response = client.post(path, json=body, headers=operator_headers)
        assert response.status_code == 403, (path, response.text)
        assert "@" not in response.text


def test_only_destination_receives_transfer(client, operator_headers, seeded, other_branch):
    with session_scope() as session:
        transfers = TransferService(session)
        line = [{"product_id": seeded["product_id"], "quantity": 1}]
        transfer = transfers.create(other_branch["id"], seeded["branch_id"], line, "t")
        transfers.dispatch(transfer.id, "t")
        path = f"/api/v1/transfers/{transfer.id}"
    assert client.post(f"{path}/cancel", headers=operator_headers).status_code == 403
    assert client.post(f"{path}/receive", headers=operator_headers).status_code == 200


def test_cannot_sell_after_leaving_branch(client, operator_headers, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 5, None, None, "t"
        )
        shift_id = PosService(session).open_shift(seeded["branch_id"], OPERATOR, 0).id
        AuthService(session).set_locations(OPERATOR, [])
    response = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift_id,
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "cash", "amount_minor": 500}],
        },
        headers=operator_headers,
    )
    assert response.status_code == 403
    with session_scope() as session:
        stock = InventoryService(session).repo.stock_row(
            seeded["branch_id"], seeded["product_id"]
        )
        assert stock.quantity == 5


def test_admin_sees_every_branch(client, admin_headers, other_branch):
    path = f"/api/v1/pos/sales/{other_branch['sale']}"
    assert client.get(path, headers=admin_headers).status_code == 200


def test_admin_assigns_locations(client, admin_headers, operator_headers, other_branch):
    body = {"email": OPERATOR, "location_ids": [other_branch["id"]]}
    path = "/api/v1/auth/user-locations"
    assert client.put(path, json=body, headers=operator_headers).status_code == 403
    assert client.put(path, json=body, headers=admin_headers).status_code == 200
    sale = client.get(f"/api/v1/pos/sales/{other_branch['sale']}", headers=operator_headers)
    assert sale.status_code == 200


def test_assigning_unknown_user_or_location(client, admin_headers, seeded):
    for body in (
        {"email": "nobody@example.com", "location_ids": [seeded["branch_id"]]},
        {"email": OPERATOR, "location_ids": [99999]},
    ):
        response = client.put("/api/v1/auth/user-locations", json=body, headers=admin_headers)
        assert response.status_code == 404
