def stock_branch(client, headers, seeded, quantity=30):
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


def create_transfer(client, headers, seeded, quantity=10):
    response = client.post(
        "/api/v1/transfers",
        json={
            "from_location_id": seeded["branch_id"],
            "to_location_id": seeded["warehouse_id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": quantity}],
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_branch_to_warehouse_transfer_moves_stock(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded, quantity=30)
    transfer = create_transfer(client, operator_headers, seeded, quantity=10)
    assert transfer["reference"] == "TR-000001"
    assert transfer["status"] == "ready"
    assert transfer["from_location_code"] == "B1"
    assert transfer["to_location_code"] == "WH"

    dispatched = client.post(
        f"/api/v1/transfers/{transfer['id']}/dispatch", headers=operator_headers
    )
    assert dispatched.status_code == 200
    assert dispatched.json()["status"] == "in_transit"

    branch_stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=operator_headers
    ).json()
    assert branch_stock[0]["quantity"] == 20

    warehouse_stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["warehouse_id"]}, headers=operator_headers
    ).json()
    assert warehouse_stock == []

    received = client.post(
        f"/api/v1/transfers/{transfer['id']}/receive", headers=operator_headers
    )
    assert received.status_code == 200
    assert received.json()["status"] == "done"

    warehouse_stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["warehouse_id"]}, headers=operator_headers
    ).json()
    assert warehouse_stock[0]["quantity"] == 10

    movements = client.get(
        "/api/v1/stock/movements", params={"limit": 10}, headers=operator_headers
    ).json()
    reasons = {(m["reason"], m["quantity_delta"]) for m in movements}
    assert ("transfer_out", -10) in reasons
    assert ("transfer_in", 10) in reasons


def test_transfer_beyond_stock_is_refused(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded, quantity=5)
    transfer = create_transfer(client, operator_headers, seeded, quantity=8)
    response = client.post(
        f"/api/v1/transfers/{transfer['id']}/dispatch", headers=operator_headers
    )
    assert response.status_code == 409
    assert response.json()["error"] == "insufficient_stock"

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=operator_headers
    ).json()
    assert stock[0]["quantity"] == 5


def test_receiving_before_dispatch_is_refused(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    transfer = create_transfer(client, operator_headers, seeded)
    response = client.post(
        f"/api/v1/transfers/{transfer['id']}/receive", headers=operator_headers
    )
    assert response.status_code == 409


def test_transfer_cannot_repeat_a_receive(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    transfer = create_transfer(client, operator_headers, seeded)
    client.post(f"/api/v1/transfers/{transfer['id']}/dispatch", headers=operator_headers)
    client.post(f"/api/v1/transfers/{transfer['id']}/receive", headers=operator_headers)
    again = client.post(f"/api/v1/transfers/{transfer['id']}/receive", headers=operator_headers)
    assert again.status_code == 409


def test_same_location_transfer_is_rejected(client, operator_headers, seeded):
    response = client.post(
        "/api/v1/transfers",
        json={
            "from_location_id": seeded["branch_id"],
            "to_location_id": seeded["branch_id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        },
        headers=operator_headers,
    )
    assert response.status_code == 422


def test_cancelled_transfer_moves_nothing(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    transfer = create_transfer(client, operator_headers, seeded)
    cancelled = client.post(
        f"/api/v1/transfers/{transfer['id']}/cancel", headers=operator_headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    dispatch = client.post(
        f"/api/v1/transfers/{transfer['id']}/dispatch", headers=operator_headers
    )
    assert dispatch.status_code == 409

    stock = client.get(
        "/api/v1/stock", params={"location_id": seeded["branch_id"]}, headers=operator_headers
    ).json()
    assert stock[0]["quantity"] == 30


def test_dispatched_transfer_cannot_be_cancelled(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    transfer = create_transfer(client, operator_headers, seeded)
    client.post(f"/api/v1/transfers/{transfer['id']}/dispatch", headers=operator_headers)
    response = client.post(
        f"/api/v1/transfers/{transfer['id']}/cancel", headers=operator_headers
    )
    assert response.status_code == 409


def test_viewer_cannot_create_a_transfer(client, viewer_headers, seeded):
    response = client.post(
        "/api/v1/transfers",
        json={
            "from_location_id": seeded["branch_id"],
            "to_location_id": seeded["warehouse_id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
        },
        headers=viewer_headers,
    )
    assert response.status_code == 403


def test_list_shows_both_directions_and_status(client, operator_headers, seeded):
    from retail_ops.core.db import session_scope
    from retail_ops.identity.service import AuthService
    from retail_ops.transfers.service import TransferService

    branch, warehouse = seeded["branch_id"], seeded["warehouse_id"]
    line = [{"product_id": seeded["product_id"], "quantity": 1}]
    with session_scope() as session:
        transfers = TransferService(session)
        outgoing = transfers.create(branch, warehouse, line, "t")
        incoming = transfers.create(warehouse, branch, line, "t")
        assert outgoing.reference == "TR-000001"
        transfers.cancel(incoming.id)
        AuthService(session).set_locations("operator@example.com", [branch])
    rows = client.get("/api/v1/transfers", headers=operator_headers).json()
    assert len(rows) == 2
    ready = client.get("/api/v1/transfers?status=ready", headers=operator_headers).json()
    assert [row["reference"] for row in ready] == ["TR-000001"]
