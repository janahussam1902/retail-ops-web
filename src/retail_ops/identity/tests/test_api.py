from conftest import ADMIN, VIEWER, token_for


def test_token_rejects_wrong_password(client):
    response = client.post(
        "/api/v1/auth/token", data={"username": ADMIN[0], "password": "wrong-password"}
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid credentials"


def test_token_rejects_unknown_user(client):
    response = client.post(
        "/api/v1/auth/token", data={"username": "nobody@example.com", "password": "whatever-1"}
    )
    assert response.status_code == 401


def test_me_returns_the_authenticated_identity(client):
    token = token_for(client, VIEWER[0], VIEWER[1])
    response = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == VIEWER[0]
    assert body["role"] == "viewer"


def test_me_lists_the_users_locations(client, admin_headers, operator_headers, seeded):
    mine = client.get("/api/v1/auth/me", headers=operator_headers).json()["location_ids"]
    assert mine == sorted([seeded["warehouse_id"], seeded["branch_id"]])
    assert client.get("/api/v1/auth/me", headers=admin_headers).json()["location_ids"] is None


def test_protected_route_without_token_is_rejected(client):
    assert client.get("/api/v1/products").status_code == 401


def test_protected_route_with_garbage_token_is_rejected(client):
    response = client.get("/api/v1/products", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401



def test_disabled_account(client, operator_headers):
    from sqlalchemy import select

    from retail_ops.core.db import session_scope
    from retail_ops.identity.models import User

    assert client.get("/api/v1/auth/me", headers=operator_headers).status_code == 200
    with session_scope() as session:
        user = session.scalar(select(User).where(User.email == "operator@example.com"))
        user.is_active = False
    assert client.get("/api/v1/auth/me", headers=operator_headers).status_code == 401


def test_expired_token(client, monkeypatch):
    from retail_ops.core.config import get_settings
    from retail_ops.core.security import create_access_token

    monkeypatch.setattr(get_settings(), "jwt_ttl_minutes", -1)
    token, _ = create_access_token(subject=ADMIN[0], role="admin", user_id=1)
    response = client.get("/api/v1/products", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_role_change_applies_to_old_token(client, admin_headers):
    from sqlalchemy import select

    from retail_ops.core.db import session_scope
    from retail_ops.identity.models import User

    product = {"sku": "OIL-1", "name": "Sunflower oil 1 L", "unit": "unit"}
    assert client.post("/api/v1/products", json=product, headers=admin_headers).status_code == 201

    with session_scope() as session:
        user = session.scalar(select(User).where(User.email == "admin@example.com"))
        user.role = "viewer"

    demoted = client.post(
        "/api/v1/products", json={"sku": "RCE-5", "name": "Rice 5 kg", "unit": "unit"},
        headers=admin_headers,
    )
    assert demoted.status_code == 403
