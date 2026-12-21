def open_shift(client, headers, location_id, float_minor=10000):
    response = client.post(
        "/api/v1/pos/shifts",
        json={"location_id": location_id, "opening_float_minor": float_minor},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def stock_branch(client, headers, seeded, quantity=20):
    response = client.post(
        "/api/v1/stock/receipts",
        json={
            "client_reference": "move-1", "note": "stock count",
            "location_id": seeded["branch_id"],
            "product_id": seeded["product_id"],
            "quantity": quantity,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text


def test_opening_a_shift_twice_is_rejected(client, operator_headers, seeded):
    open_shift(client, operator_headers, seeded["branch_id"])
    duplicate = client.post(
        "/api/v1/pos/shifts",
        json={"location_id": seeded["branch_id"], "opening_float_minor": 0},
        headers=operator_headers,
    )
    assert duplicate.status_code == 409


def test_shift_cannot_open_at_the_warehouse(client, operator_headers, seeded):
    response = client.post(
        "/api/v1/pos/shifts",
        json={"location_id": seeded["warehouse_id"], "opening_float_minor": 0},
        headers=operator_headers,
    )
    assert response.status_code == 422


def test_sale_takes_stock_and_returns_change(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded, quantity=20)
    shift = open_shift(client, operator_headers, seeded["branch_id"])

    sale = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 3}],
            "payments": [{"method": "cash", "amount_minor": 2000}],
        },
        headers=operator_headers,
    )
    assert sale.status_code == 201, sale.text
    body = sale.json()
    assert body["total_minor"] == 1500
    assert body["change_minor"] == 500
    assert body["reference"].endswith("-000001")

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=operator_headers
    ).json()
    assert stock[0]["quantity"] == 17

    movements = client.get(
        "/api/v1/stock/movements",
        params={"location_id": seeded["branch_id"], "limit": 5},
        headers=operator_headers,
    ).json()
    assert movements[0]["quantity_delta"] == -3
    assert movements[0]["reference"] == body["reference"]


def test_sale_with_short_payment_is_rejected(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    response = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 2}],
            "payments": [{"method": "cash", "amount_minor": 500}],
        },
        headers=operator_headers,
    )
    assert response.status_code == 422


def test_card_payment_above_the_total_is_rejected(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    response = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "card", "amount_minor": 900}],
        },
        headers=operator_headers,
    )
    assert response.status_code == 422


def test_sale_without_enough_stock(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded, quantity=1)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    response = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 5}],
            "payments": [{"method": "cash", "amount_minor": 5000}],
        },
        headers=operator_headers,
    )
    assert response.status_code == 409

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=operator_headers
    ).json()
    assert stock[0]["quantity"] == 1


def test_close_shift_variance(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"], float_minor=10000)
    client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 2}],
            "payments": [{"method": "cash", "amount_minor": 1000}],
        },
        headers=operator_headers,
    )
    closed = client.post(
        f"/api/v1/pos/shifts/{shift['id']}/close",
        json={"closing_count_minor": 10900},
        headers=operator_headers,
    )
    assert closed.status_code == 200, closed.text
    body = closed.json()
    assert body["cash_sales_minor"] == 1000
    assert body["expected_cash_minor"] == 11000
    assert body["variance_minor"] == -100
    assert body["shift"]["status"] == "closed"


def test_sale_on_a_closed_shift_is_rejected(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    client.post(
        f"/api/v1/pos/shifts/{shift['id']}/close",
        json={"closing_count_minor": 10000},
        headers=operator_headers,
    )
    response = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "cash", "amount_minor": 500}],
        },
        headers=operator_headers,
    )
    assert response.status_code == 409


def test_viewer_cannot_open_a_shift(client, viewer_headers, seeded):
    response = client.post(
        "/api/v1/pos/shifts",
        json={"location_id": seeded["branch_id"], "opening_float_minor": 0},
        headers=viewer_headers,
    )
    assert response.status_code == 403



def test_close_shift_with_change(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"], float_minor=10000)
    client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "cash", "amount_minor": 2000}],
        },
        headers=operator_headers,
    )
    closed = client.post(
        f"/api/v1/pos/shifts/{shift['id']}/close",
        json={"closing_count_minor": 10500},
        headers=operator_headers,
    )
    assert closed.status_code == 200, closed.text
    body = closed.json()
    assert body["change_given_minor"] == 1500
    assert body["cash_sales_minor"] == 500
    assert body["expected_cash_minor"] == 10500
    assert body["variance_minor"] == 0


def test_retry_returns_same_sale(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    payload = {
        "shift_id": shift["id"],
        "client_reference": "till-1-0007",
        "lines": [{"product_id": seeded["product_id"], "quantity": 2}],
        "payments": [{"method": "cash", "amount_minor": 1000}],
    }
    first = client.post("/api/v1/pos/sales", json=payload, headers=operator_headers)
    assert first.status_code == 201, first.text

    retry = client.post("/api/v1/pos/sales", json=payload, headers=operator_headers)
    assert retry.status_code == 200, retry.text
    assert retry.json()["id"] == first.json()["id"]
    assert retry.json()["reference"] == first.json()["reference"]

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=operator_headers
    ).json()
    assert stock[0]["quantity"] == 18


def test_sales_without_client_reference(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    payload = {
        "shift_id": shift["id"],
        "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        "payments": [{"method": "cash", "amount_minor": 500}],
    }
    first = client.post("/api/v1/pos/sales", json=payload, headers=operator_headers)
    second = client.post("/api/v1/pos/sales", json=payload, headers=operator_headers)
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] != second.json()["id"]


def test_retry_after_shift_closed(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    payload = {
        "shift_id": shift["id"],
        "client_reference": "till-1-0008",
        "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        "payments": [{"method": "cash", "amount_minor": 500}],
    }
    first = client.post("/api/v1/pos/sales", json=payload, headers=operator_headers)
    assert first.status_code == 201, first.text
    client.post(
        f"/api/v1/pos/shifts/{shift['id']}/close",
        json={"closing_count_minor": 10000},
        headers=operator_headers,
    )
    retry = client.post("/api/v1/pos/sales", json=payload, headers=operator_headers)
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]


def test_admin_voids_sale(client, admin_headers, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded, quantity=10)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    sale = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 3}],
            "payments": [{"method": "cash", "amount_minor": 1500}],
        },
        headers=operator_headers,
    ).json()

    voided = client.post(
        f"/api/v1/pos/sales/{sale['id']}/void",
        json={"reason": "customer changed their mind"},
        headers=admin_headers,
    )
    assert voided.status_code == 200, voided.text
    body = voided.json()
    assert body["voided_by"] == "admin@example.com"
    assert body["void_reason"] == "customer changed their mind"

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=operator_headers
    ).json()
    assert stock[0]["quantity"] == 10

    movements = client.get(
        "/api/v1/stock/movements", params={"limit": 5}, headers=operator_headers
    ).json()
    assert movements[0]["reason"] == "sale_void"
    assert movements[0]["reference"] == sale["reference"]


def test_operator_cannot_void(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    sale = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "cash", "amount_minor": 500}],
        },
        headers=operator_headers,
    ).json()
    response = client.post(
        f"/api/v1/pos/sales/{sale['id']}/void",
        json={"reason": "changed my mind"},
        headers=operator_headers,
    )
    assert response.status_code == 403


def test_void_needs_reason(client, admin_headers, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    sale = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "cash", "amount_minor": 500}],
        },
        headers=operator_headers,
    ).json()
    response = client.post(
        f"/api/v1/pos/sales/{sale['id']}/void", json={"reason": ""}, headers=admin_headers
    )
    assert response.status_code == 422


def test_voided_sale_not_in_report(client, admin_headers, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    kept = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 2}],
            "payments": [{"method": "cash", "amount_minor": 1000}],
        },
        headers=operator_headers,
    ).json()
    dropped = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "cash", "amount_minor": 500}],
        },
        headers=operator_headers,
    ).json()
    client.post(
        f"/api/v1/pos/sales/{dropped['id']}/void",
        json={"reason": "wrong item"},
        headers=admin_headers,
    )

    report = client.get("/api/v1/reports/sales/daily", headers=operator_headers).json()
    assert report["sales_count"] == 1
    assert report["gross_minor"] == kept["total_minor"]
    assert report["voided_count"] == 1
