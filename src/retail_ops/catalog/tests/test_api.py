def test_admin_creates_a_product(client, admin_headers):
    response = client.post(
        "/api/v1/products",
        json={"sku": " sug-1 ", "name": "Sugar 1 kg", "unit": "unit"},
        headers=admin_headers,
    )
    assert response.status_code == 201
    assert response.json()["sku"] == "SUG-1"


def test_duplicate_sku_is_rejected(client, admin_headers):
    payload = {"sku": "SUG-1", "name": "Sugar 1 kg", "unit": "unit"}
    assert client.post("/api/v1/products", json=payload, headers=admin_headers).status_code == 201
    duplicate = client.post("/api/v1/products", json=payload, headers=admin_headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"] == "conflict"


def test_viewer_cannot_create_a_product(client, viewer_headers):
    response = client.post(
        "/api/v1/products",
        json={"sku": "OIL-1", "name": "Oil", "unit": "unit"},
        headers=viewer_headers,
    )
    assert response.status_code == 403


def test_operator_cannot_create_locations(client, operator_headers):
    response = client.post(
        "/api/v1/locations",
        json={"code": "B9", "name": "Branch 9", "kind": "branch"},
        headers=operator_headers,
    )
    assert response.status_code == 403





def test_lookup_by_barcode(client, admin_headers, viewer_headers):
    created = client.post(
        "/api/v1/products",
        json={
            "sku": "MIL-1",
            "name": "Milk 1 L",
            "unit": "unit",
            "price_minor": 3400,
            "barcode": " 6221031234567 ",
        },
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["barcode"] == "6221031234567"

    found = client.get("/api/v1/products/by-barcode/6221031234567", headers=viewer_headers)
    assert found.status_code == 200
    assert found.json()["sku"] == "MIL-1"


def test_lookup_unknown_barcode(client, viewer_headers):
    response = client.get("/api/v1/products/by-barcode/0000000000000", headers=viewer_headers)
    assert response.status_code == 404


def test_duplicate_barcode(client, admin_headers):
    first = {"sku": "MIL-1", "name": "Milk 1 L", "unit": "unit", "barcode": "6221031234567"}
    second = {"sku": "MIL-2", "name": "Milk 2 L", "unit": "unit", "barcode": "6221031234567"}
    assert client.post("/api/v1/products", json=first, headers=admin_headers).status_code == 201
    duplicate = client.post("/api/v1/products", json=second, headers=admin_headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"] == "conflict"


def test_barcode_with_spaces_is_rejected(client, admin_headers):
    response = client.post(
        "/api/v1/products",
        json={"sku": "MLK-1", "name": "Milk 1 L", "barcode": "6221 0310"},
        headers=admin_headers,
    )
    assert response.status_code == 422


def test_lookup_inactive_product(client, admin_headers, viewer_headers):
    from retail_ops.catalog.models import Product
    from retail_ops.core.db import session_scope

    client.post(
        "/api/v1/products",
        json={"sku": "MLK-1", "name": "Milk 1 L", "price_minor": 2100, "barcode": "6221031000057"},
        headers=admin_headers,
    )
    with session_scope() as session:
        product = session.query(Product).filter(Product.sku == "MLK-1").one()
        product.is_active = False

    response = client.get(
        "/api/v1/products/by-barcode/6221031000057", headers=viewer_headers
    )
    assert response.status_code == 409


def create_product(client, headers, **overrides):
    payload = {"sku": "MLK-1", "name": "Milk 1 L", "unit": "unit", "price_minor": 2000}
    payload.update(overrides)
    response = client.post("/api/v1/products", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_price_history(client, admin_headers):
    product = create_product(client, admin_headers)
    response = client.patch(
        f"/api/v1/products/{product['id']}", json={"price_minor": 2250}, headers=admin_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["price_minor"] == 2250

    history = client.get(
        f"/api/v1/products/{product['id']}/price-history", headers=admin_headers
    ).json()
    assert len(history) == 1
    assert history[0]["old_price_minor"] == 2000
    assert history[0]["new_price_minor"] == 2250
    assert history[0]["changed_by"] == "admin@example.com"


def test_no_price_history_without_change(client, admin_headers):
    product = create_product(client, admin_headers)
    client.patch(f"/api/v1/products/{product['id']}", json={"name": "Milk 1 L fresh"}, headers=admin_headers)
    client.patch(f"/api/v1/products/{product['id']}", json={"price_minor": 2000}, headers=admin_headers)
    assert client.get(
        f"/api/v1/products/{product['id']}/price-history", headers=admin_headers
    ).json() == []


def test_price_cannot_be_set_below_zero(client, admin_headers):
    product = create_product(client, admin_headers)
    response = client.patch(
        f"/api/v1/products/{product['id']}", json={"price_minor": -1}, headers=admin_headers
    )
    assert response.status_code == 422


def test_operator_cannot_change_a_price(client, admin_headers, operator_headers):
    product = create_product(client, admin_headers)
    response = client.patch(
        f"/api/v1/products/{product['id']}", json={"price_minor": 100}, headers=operator_headers
    )
    assert response.status_code == 403


def test_deactivated_product_stops_selling(client, admin_headers, operator_headers, seeded):
    product = create_product(client, admin_headers, sku="WTR-99", barcode="6221031000095")
    client.post(
        "/api/v1/stock/receipts",
        json={"client_reference": "move-1", "note": "stock count", "location_id": seeded["branch_id"], "product_id": product["id"], "quantity": 5},
        headers=operator_headers,
    )
    client.patch(
        f"/api/v1/products/{product['id']}", json={"is_active": False}, headers=admin_headers
    )
    lookup = client.get(
        "/api/v1/products/by-barcode/6221031000095", headers=admin_headers
    )
    assert lookup.status_code == 409


def test_barcode_can_be_moved_to_another_product(client, admin_headers):
    first = create_product(client, admin_headers, sku="MLK-1", barcode="6221031000057")
    second = create_product(client, admin_headers, sku="MLK-2")
    clash = client.patch(
        f"/api/v1/products/{second['id']}", json={"barcode": "6221031000057"}, headers=admin_headers
    )
    assert clash.status_code == 409

    client.patch(f"/api/v1/products/{first['id']}", json={"barcode": None}, headers=admin_headers)
    moved = client.patch(
        f"/api/v1/products/{second['id']}", json={"barcode": "6221031000057"}, headers=admin_headers
    )
    assert moved.status_code == 200
    assert moved.json()["barcode"] == "6221031000057"


def test_unknown_product_cannot_be_edited(client, admin_headers):
    response = client.patch("/api/v1/products/4242", json={"name": "Ghost"}, headers=admin_headers)
    assert response.status_code == 404
