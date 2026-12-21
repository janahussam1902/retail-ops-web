def create_supplier(client, headers, code="SUP-1", name="Delta Foods"):
    response = client.post(
        "/api/v1/purchasing/suppliers",
        json={"code": code, "name": name, "email": "orders@delta.example"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_order(client, headers, seeded, supplier_id, quantity=10):
    response = client.post(
        "/api/v1/purchasing/orders",
        json={
            "supplier_id": supplier_id,
            "location_id": seeded["warehouse_id"],
            "lines": [
                {"product_id": seeded["product_id"], "quantity": quantity, "unit_cost_minor": 300}
            ],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_supplier_codes_are_unique(client, admin_headers):
    create_supplier(client, admin_headers)
    duplicate = client.post(
        "/api/v1/purchasing/suppliers",
        json={"code": "sup-1", "name": "Delta again"},
        headers=admin_headers,
    )
    assert duplicate.status_code == 409


def test_operator_cannot_create_a_supplier(client, operator_headers):
    response = client.post(
        "/api/v1/purchasing/suppliers",
        json={"code": "SUP-9", "name": "Someone"},
        headers=operator_headers,
    )
    assert response.status_code == 403


def test_partial_receipt(client, admin_headers, seeded):
    supplier = create_supplier(client, admin_headers)
    order = create_order(client, admin_headers, seeded, supplier["id"], quantity=10)
    assert order["reference"] == "PO-000001"
    assert order["status"] == "open"

    receipt = client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": "gr-1", "lines": [{"order_line_id": order["lines"][0]["id"], "quantity": 4}]},
        headers=admin_headers,
    )
    assert receipt.status_code == 201, receipt.text
    assert receipt.json()["order_status"] == "partially_received"

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["warehouse_id"]}, headers=admin_headers
    ).json()
    assert stock[0]["quantity"] == 4

    movements = client.get(
        "/api/v1/stock/movements",
        params={"location_id": seeded["warehouse_id"]},
        headers=admin_headers,
    ).json()
    assert movements[0]["reference"] == "PO-000001"
    assert movements[0]["reason"] == "receipt"


def test_full_receipt(client, admin_headers, seeded):
    supplier = create_supplier(client, admin_headers)
    order = create_order(client, admin_headers, seeded, supplier["id"], quantity=6)
    line_id = order["lines"][0]["id"]
    client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": "gr-2", "lines": [{"order_line_id": line_id, "quantity": 2}]},
        headers=admin_headers,
    )
    second = client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": "gr-3", "lines": [{"order_line_id": line_id, "quantity": 4}]},
        headers=admin_headers,
    )
    assert second.status_code == 201
    assert second.json()["order_status"] == "received"

    again = client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": "gr-4", "lines": [{"order_line_id": line_id, "quantity": 1}]},
        headers=admin_headers,
    )
    assert again.status_code == 409


def test_receiving_more_than_outstanding_is_rejected(client, admin_headers, seeded):
    supplier = create_supplier(client, admin_headers)
    order = create_order(client, admin_headers, seeded, supplier["id"], quantity=5)
    response = client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": "gr-5", "lines": [{"order_line_id": order["lines"][0]["id"], "quantity": 6}]},
        headers=admin_headers,
    )
    assert response.status_code == 422


def test_line_from_another_order_is_rejected(client, admin_headers, seeded):
    supplier = create_supplier(client, admin_headers)
    first = create_order(client, admin_headers, seeded, supplier["id"], quantity=3)
    second = create_order(client, admin_headers, seeded, supplier["id"], quantity=3)
    response = client.post(
        f"/api/v1/purchasing/orders/{second['id']}/receipts",
        json={"client_reference": "gr-6", "lines": [{"order_line_id": first["lines"][0]["id"], "quantity": 1}]},
        headers=admin_headers,
    )
    assert response.status_code == 404


def test_order_with_received_stock_cannot_be_cancelled(client, admin_headers, seeded):
    supplier = create_supplier(client, admin_headers)
    order = create_order(client, admin_headers, seeded, supplier["id"], quantity=2)
    client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": "gr-7", "lines": [{"order_line_id": order["lines"][0]["id"], "quantity": 1}]},
        headers=admin_headers,
    )
    response = client.post(
        f"/api/v1/purchasing/orders/{order['id']}/cancel", headers=admin_headers
    )
    assert response.status_code == 409


def test_cancelled_order_takes_no_stock(client, admin_headers, seeded):
    supplier = create_supplier(client, admin_headers)
    order = create_order(client, admin_headers, seeded, supplier["id"], quantity=2)
    cancelled = client.post(
        f"/api/v1/purchasing/orders/{order['id']}/cancel", headers=admin_headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    receipt = client.post(
        f"/api/v1/purchasing/orders/{order['id']}/receipts",
        json={"client_reference": "gr-8", "lines": [{"order_line_id": order["lines"][0]["id"], "quantity": 1}]},
        headers=admin_headers,
    )
    assert receipt.status_code == 409


def test_viewer_cannot_create_an_order(client, admin_headers, viewer_headers, seeded):
    supplier = create_supplier(client, admin_headers)
    response = client.post(
        "/api/v1/purchasing/orders",
        json={
            "supplier_id": supplier["id"],
            "location_id": seeded["warehouse_id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        },
        headers=viewer_headers,
    )
    assert response.status_code == 403

