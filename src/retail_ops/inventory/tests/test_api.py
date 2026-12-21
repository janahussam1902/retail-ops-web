def test_receipt_then_issue_moves_stock(client, operator_headers, seeded):
    receipt = client.post(
        "/api/v1/stock/receipts",
        json={
            "client_reference": "move-1", "note": "stock count",
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity": 120,
            "reference": "PO-1001",
        },
        headers=operator_headers,
    )
    assert receipt.status_code == 201
    assert receipt.json()["stock"]["quantity"] == 120

    issue = client.post(
        "/api/v1/stock/issues",
        json={
            "client_reference": "move-2", "note": "stock count",
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity": 20,
            "reference": "SO-2001",
        },
        headers=operator_headers,
    )
    assert issue.status_code == 201
    assert issue.json()["stock"]["quantity"] == 100

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["warehouse_id"]}, headers=operator_headers
    ).json()
    assert len(stock) == 1
    assert stock[0]["quantity"] == 100


def test_issue_beyond_available_stock_is_rejected(client, operator_headers, seeded):
    client.post(
        "/api/v1/stock/receipts",
        json={
            "client_reference": "move-3", "note": "stock count",
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity": 10,
        },
        headers=operator_headers,
    )
    response = client.post(
        "/api/v1/stock/issues",
        json={
            "client_reference": "move-4", "note": "stock count",
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity": 11,
        },
        headers=operator_headers,
    )
    assert response.status_code == 409
    assert response.json()["error"] == "insufficient_stock"

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["warehouse_id"]}, headers=operator_headers
    ).json()
    assert stock[0]["quantity"] == 10


def test_unknown_product_is_rejected(client, operator_headers, seeded):
    response = client.post(
        "/api/v1/stock/receipts",
        json={"client_reference": "move-5", "note": "stock count", "location_id": seeded["warehouse_id"], "product_id": 999, "quantity": 5},
        headers=operator_headers,
    )
    assert response.status_code == 404


def test_zero_quantity_is_rejected_by_validation(client, operator_headers, seeded):
    response = client.post(
        "/api/v1/stock/receipts",
        json={"client_reference": "move-6", "note": "stock count", "location_id": seeded["warehouse_id"], "product_id": seeded["product_id"], "quantity": 0},
        headers=operator_headers,
    )
    assert response.status_code == 422


def test_movements_are_recorded_with_the_actor(client, operator_headers, seeded):
    client.post(
        "/api/v1/stock/receipts",
        json={"client_reference": "move-7", "note": "stock count", "location_id": seeded["warehouse_id"], "product_id": seeded["product_id"], "quantity": 7},
        headers=operator_headers,
    )
    movements = client.get("/api/v1/stock/movements", headers=operator_headers).json()
    assert len(movements) == 1
    assert movements[0]["quantity_delta"] == 7
    assert movements[0]["reason"] == "receipt"
    assert movements[0]["created_by"] == "operator@example.com"


def test_admin_adjusts_the_balance_with_a_reason(client, admin_headers, operator_headers, seeded):
    client.post(
        "/api/v1/stock/receipts",
        json={"client_reference": "move-8", "note": "stock count", "location_id": seeded["warehouse_id"], "product_id": seeded["product_id"], "quantity": 12},
        headers=operator_headers,
    )
    response = client.post(
        "/api/v1/stock/adjustments",
        json={
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity_delta": -2,
            "client_reference": "adjust-1",
            "note": "stock count, two missing",
        },
        headers=admin_headers,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["movement"]["reason"] == "adjustment"
    assert body["stock"]["quantity"] == 10
    assert body["movement"]["created_by"] == "admin@example.com"


def test_operator_cannot_adjust_stock(client, operator_headers, seeded):
    response = client.post(
        "/api/v1/stock/adjustments",
        json={
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity_delta": 1,
            "client_reference": "adjust-2",
            "note": "found one more",
        },
        headers=operator_headers,
    )
    assert response.status_code == 403


def test_adjustment_needs_a_delta_and_a_note(client, admin_headers, seeded):
    no_delta = client.post(
        "/api/v1/stock/adjustments",
        json={
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity_delta": 0,
            "client_reference": "adjust-3",
            "note": "nothing changed",
        },
        headers=admin_headers,
    )
    assert no_delta.status_code == 422

    no_note = client.post(
        "/api/v1/stock/adjustments",
        json={
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "quantity_delta": 1,
            "client_reference": "adjust-2",
        },
        headers=admin_headers,
    )
    assert no_note.status_code == 422


def test_reconciliation_clean(client, admin_headers, operator_headers, seeded):
    client.post(
        "/api/v1/stock/receipts",
        json={"client_reference": "move-9", "note": "stock count", "location_id": seeded["warehouse_id"], "product_id": seeded["product_id"], "quantity": 4},
        headers=operator_headers,
    )
    response = client.get("/api/v1/stock/reconciliation", headers=admin_headers)
    assert response.status_code == 200, response.text
    assert response.json() == {"checked": 1, "discrepancies": []}


def test_reconciliation_admin_only(client, operator_headers):
    assert client.get("/api/v1/stock/reconciliation", headers=operator_headers).status_code == 403


def test_adjustment_retry(client, admin_headers, seeded):
    place = {"location_id": seeded["warehouse_id"], "product_id": seeded["product_id"]}
    body = {**place, "quantity_delta": 10, "note": "count", "client_reference": "a1"}
    for _ in range(2):
        response = client.post("/api/v1/stock/adjustments", json=body, headers=admin_headers)
        assert response.json()["stock"]["quantity"] == 10
    other = {**body, "quantity_delta": 4}
    response = client.post("/api/v1/stock/adjustments", json=other, headers=admin_headers)
    assert response.status_code == 409


def test_retry_after_the_product_is_switched_off(client, admin_headers, seeded):
    body = {
        "location_id": seeded["warehouse_id"],
        "product_id": seeded["product_id"],
        "quantity": 5,
        "note": "delivery",
        "client_reference": "r1",
    }

    def receive(**change):
        return client.post("/api/v1/stock/receipts", json={**body, **change}, headers=admin_headers)

    first = receive()
    path = f"/api/v1/products/{seeded['product_id']}"
    assert client.patch(path, json={"is_active": False}, headers=admin_headers).status_code == 200
    assert receive().json()["movement"]["id"] == first.json()["movement"]["id"]
    assert receive(client_reference="r2").status_code == 409
