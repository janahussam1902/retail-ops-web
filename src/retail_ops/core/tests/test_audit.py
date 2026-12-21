import pytest

from conftest import ADMIN, OPERATOR
from retail_ops.core.api import AuditFilters
from retail_ops.core.db import session_scope
from retail_ops.core.models import AuditEntry

AUDIT = "/api/v1/audit"


def test_changes_are_recorded(client, admin_headers, operator_headers, seeded):
    path = f"/api/v1/products/{seeded['product_id']}"
    client.patch(path, json={"is_active": False}, headers=admin_headers)
    client.patch(path, json={"is_active": False}, headers=operator_headers)
    rows = client.get(AUDIT, headers=admin_headers).json()
    assert [(row["user_email"], row["action"]) for row in rows] == [(ADMIN[0], "update_product")]
    assert rows[0]["details"] == {
        "id": seeded["product_id"], "product_id": seeded["product_id"], "is_active": False
    }


def test_failed_change_is_not_recorded(client, admin_headers):
    body = {"sku": "WTR-15", "name": "again"}
    assert client.post("/api/v1/products", json=body, headers=admin_headers).status_code == 409
    assert client.get(AUDIT, headers=admin_headers).json() == []


def test_private_values_are_left_out(client, admin_headers, operator_headers):
    secret = "a-secret-password"
    user = {"email": "n@example.com", "password": secret, "role": "viewer"}
    client.post("/api/v1/auth/users", json=user, headers=admin_headers)
    body = {"current_password": OPERATOR[1], "new_password": secret}
    client.post("/api/v1/auth/password", json=body, headers=operator_headers)
    with session_scope() as session:
        rows = session.query(AuditEntry).all()
    assert {row.action for row in rows} == {"create_user", "change_password"}
    for row in rows:
        assert secret not in row.details
        assert OPERATOR[1] not in row.details


def test_filters(client, admin_headers, operator_headers, seeded):
    body = {"location_id": seeded["branch_id"]}
    shift = client.post("/api/v1/pos/shifts", json=body, headers=operator_headers).json()["id"]
    supplier = {"code": "S", "name": "Supplier"}
    client.post("/api/v1/purchasing/suppliers", json=supplier, headers=admin_headers)

    def actions(**params):
        rows = client.get(AUDIT, params=params, headers=admin_headers).json()
        return [row["action"] for row in rows]

    assert actions() == ["create_supplier", "open_shift"]
    assert actions(user_email=OPERATOR[0]) == ["open_shift"]
    assert actions(action="create_supplier") == ["create_supplier"]
    assert shift
    assert client.get(AUDIT, headers=operator_headers).status_code == 403


def test_every_route_needs_a_token(client):
    """Only login and the health checks are open."""
    paths = client.get("/openapi.json").json()["paths"]
    is_open = {
        (method, path)
        for path, methods in paths.items()
        for method in methods
        if client.request(method, path.replace("{", "").replace("}", "")).status_code != 401
        and client.request(method, "/".join("1" if "{" in p else p for p in path.split("/"))
                           ).status_code != 401
    }
    assert is_open == {
        ("post", "/api/v1/auth/token"), ("get", "/health/live"), ("get", "/health/ready")
    }


def test_page_size_is_limited():
    with pytest.raises(ValueError):
        AuditFilters(limit=501)
