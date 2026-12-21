from retail_ops.analytics.periods import today
from retail_ops.pos.tests.test_api import open_shift, stock_branch


def sell(client, headers, shift_id, product_id, quantity, payments):
    response = client.post(
        "/api/v1/pos/sales",
        json={"shift_id": shift_id, "lines": [{"product_id": product_id, "quantity": quantity}], "payments": payments},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def dataset(client, headers, **params):
    day = today().isoformat()
    response = client.get(
        "/api/v1/analytics/dataset", params={"from": day, "to": day, **params}, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_dataset_counts_sales_money_and_stock(client, admin_headers, operator_headers, seeded):
    client.patch(f"/api/v1/products/{seeded['product_id']}", json={"cost_minor": 300, "category": "Drinks"}, headers=admin_headers)
    stock_branch(client, operator_headers, seeded, quantity=20)
    shift = open_shift(client, operator_headers, seeded["branch_id"])
    sell(client, operator_headers, shift["id"], seeded["product_id"], 3, [{"method": "cash", "amount_minor": 1500}])
    sell(client, operator_headers, shift["id"], seeded["product_id"], 2, [{"method": "card", "amount_minor": 1000}])
    voided = sell(client, operator_headers, shift["id"], seeded["product_id"], 1, [{"method": "cash", "amount_minor": 500}])
    assert client.post(f"/api/v1/pos/sales/{voided['id']}/void", json={"reason": "wrong item"}, headers=admin_headers).status_code == 200
    assert client.post(
        "/api/v1/expenses",
        json={"location_id": seeded["branch_id"], "category": "Rent", "amount_minor": 700},
        headers=operator_headers,
    ).status_code == 201

    data = dataset(client, operator_headers, location_id=seeded["branch_id"])
    k = data["kpis"]
    assert k["revenue"] == 2500
    assert k["orders"] == 2
    assert k["items"] == 5
    assert k["grossProfit"] == 2500 - 5 * 300
    assert k["expenses"] == 700
    assert k["net"] == 2500 - 700
    assert data["payments"] == {"cash": 1500, "card": 1000}
    product = next(p for p in data["products"] if p["id"] == seeded["product_id"])
    assert product["stock"] == 15
    assert product["category"] == "Drinks"
    assert data["categories"][0]["category"] == "Drinks"
    assert sum(c["orders"] for c in data["hourly"]) == 2
    assert data["daily"][-1]["revenue"] == 2500


def test_dataset_respects_branch_access(client, admin_headers, seeded):
    other = client.post("/api/v1/locations", json={"code": "B9", "name": "Other", "kind": "branch"}, headers=admin_headers).json()
    client.post("/api/v1/auth/users", json={"email": "solo@example.com", "password": "solo-password-1", "role": "viewer"}, headers=admin_headers)
    client.put("/api/v1/auth/user-locations", json={"email": "solo@example.com", "location_ids": [seeded["branch_id"]]}, headers=admin_headers)
    token = client.post("/api/v1/auth/token", data={"username": "solo@example.com", "password": "solo-password-1"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    day = today().isoformat()
    response = client.get("/api/v1/analytics/dataset", params={"from": day, "to": day, "location_id": other["id"]}, headers=headers)
    assert response.status_code == 403
