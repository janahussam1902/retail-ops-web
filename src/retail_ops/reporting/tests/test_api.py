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


def sell(client, headers, seeded, quantity=1, method="cash", amount=500):
    shift = client.get(
        "/api/v1/pos/shifts/current", params={"location_id": seeded["branch_id"]}, headers=headers
    ).json()
    if shift is None:
        shift = client.post(
            "/api/v1/pos/shifts",
            json={"location_id": seeded["branch_id"], "opening_float_minor": 0},
            headers=headers,
        ).json()
    response = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": quantity}],
            "payments": [{"method": method, "amount_minor": amount}],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_daily_report_answers_without_a_date(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    sell(client, operator_headers, seeded, quantity=2, amount=1000)
    response = client.get("/api/v1/reports/sales/daily", headers=operator_headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["sales_count"] == 1
    assert body["gross_minor"] == 1000
    assert body["cash_minor"] == 1000
    assert body["card_minor"] == 0
    assert body["timezone"] == "Africa/Cairo"


def test_daily_report_filters_by_location(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    sell(client, operator_headers, seeded)
    other = client.get(
        "/api/v1/reports/sales/daily", params={"location_id": seeded["warehouse_id"]},
        headers=operator_headers,
    )
    assert other.status_code == 200
    assert other.json()["sales_count"] == 0
    assert other.json()["locations"] == []


def test_daily_report_rejects_a_bad_date(client, operator_headers):
    response = client.get(
        "/api/v1/reports/sales/daily", params={"date": "11-12-2026"}, headers=operator_headers
    )
    assert response.status_code == 422


def test_daily_report_needs_a_token(client):
    assert client.get("/api/v1/reports/sales/daily").status_code == 401
