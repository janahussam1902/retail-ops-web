import pytest

from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError
from retail_ops.purchasing.service import PurchasingService


@pytest.fixture()
def order(engine, seeded):
    with session_scope() as session:
        sugar = CatalogService(session).create_product("SUG-1", "Sugar", "unit", 4250).id
        purchasing = PurchasingService(session)
        supplier = purchasing.create_supplier("SUP-1", "Delta Foods", None)
        created = purchasing.create_order(
            supplier.id,
            seeded["warehouse_id"],
            [{"product_id": product, "quantity": 100} for product in (seeded["product_id"], sugar)],
            "t",
        )
        return {"id": created.id, "lines": [line.id for line in created.lines]}


def receive(client, headers, order, reference, *quantities):
    lines = [
        {"order_line_id": line, "quantity": quantity}
        for line, quantity in zip(order["lines"], quantities, strict=False)
    ]
    return client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": reference, "lines": lines},
        headers=headers,
    )


def test_repeated_receipt_is_saved_once(client, operator_headers, order):
    first = receive(client, operator_headers, order, "a", 50)
    again = receive(client, operator_headers, order, "a", 50)
    assert first.json()["reference"] == again.json()["reference"]
    assert receive(client, operator_headers, order, "a", 40).status_code == 409

    stock = client.get("/api/v1/stock", headers=operator_headers).json()
    assert [row["quantity"] for row in stock] == [50]


def test_last_receipt_can_be_repeated(client, operator_headers, order):
    for _ in range(2):
        response = receive(client, operator_headers, order, "a", 100, 100)
        assert response.json()["order_status"] == "received"


def test_one_full_line_is_not_a_received_order(client, operator_headers, order):
    response = receive(client, operator_headers, order, "a", 100)
    assert response.json()["order_status"] == "partially_received"


def test_orders_by_status(client, operator_headers, order):
    path = "/api/v1/purchasing/orders"
    for status, expected in (("open", 1), ("received", 0)):
        rows = client.get(path, params={"status": status}, headers=operator_headers).json()
        assert len(rows) == expected


def test_inactive_supplier_is_refused(engine, seeded):
    with session_scope() as session:
        purchasing = PurchasingService(session)
        supplier = purchasing.create_supplier("SUP-1", "Delta Foods", None)
        supplier.is_active = False
        line = {"product_id": seeded["product_id"], "quantity": 1}
        with pytest.raises(ConflictError):
            purchasing.create_order(supplier.id, seeded["warehouse_id"], [line], "t")


def test_close_a_short_delivery(client, operator_headers, order):
    path = f"/api/v1/purchasing/orders/{order['id']}/close"
    body = {"reason": "supplier is out of stock"}
    assert client.post(path, json=body, headers=operator_headers).status_code == 409
    receive(client, operator_headers, order, "a", 50)
    closed = client.post(path, json=body, headers=operator_headers).json()
    assert (closed["status"], closed["closed_by"]) == ("closed", "operator@example.com")
    assert receive(client, operator_headers, order, "b", 10).status_code == 409
    assert receive(client, operator_headers, order, "a", 50).status_code == 201
    cancel = client.post(path.replace("close", "cancel"), headers=operator_headers)
    assert cancel.status_code == 409
