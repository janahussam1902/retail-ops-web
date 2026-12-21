from retail_ops.analytics.periods import today


def test_expenses_are_listed_by_period_and_removed_by_admins(client, admin_headers, operator_headers, seeded):
    created = client.post(
        "/api/v1/expenses",
        json={"location_id": seeded["branch_id"], "category": " Electricity ", "amount_minor": 41000, "note": "December"},
        headers=operator_headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["category"] == "Electricity"
    day = today().isoformat()
    listed = client.get("/api/v1/expenses", params={"from": day, "to": day}, headers=operator_headers).json()
    assert [e["amount_minor"] for e in listed] == [41000]
    expense_id = created.json()["id"]
    assert client.delete(f"/api/v1/expenses/{expense_id}", headers=operator_headers).status_code == 403
    assert client.delete(f"/api/v1/expenses/{expense_id}", headers=admin_headers).status_code == 204


def test_expense_amount_must_be_positive(client, operator_headers, seeded):
    response = client.post(
        "/api/v1/expenses",
        json={"location_id": seeded["branch_id"], "category": "Rent", "amount_minor": 0},
        headers=operator_headers,
    )
    assert response.status_code == 422
