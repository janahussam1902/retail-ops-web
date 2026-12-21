import pytest

from conftest import ADMIN, OPERATOR, token_for
from retail_ops.identity.schemas import UserUpdate

USERS = "/api/v1/auth/users"


@pytest.fixture()
def operator_id(client, admin_headers):
    rows = client.get(USERS, headers=admin_headers).json()
    return next(row["id"] for row in rows if row["email"] == OPERATOR[0])


def me(client, headers):
    return client.get("/api/v1/auth/me", headers=headers).status_code


def test_create_user(client, admin_headers, seeded):
    body = {
        "email": "New@Example.com",
        "password": "new-password-1",
        "role": "operator",
        "location_ids": [seeded["branch_id"]],
    }
    created = client.post(USERS, json=body, headers=admin_headers)
    assert created.status_code == 201
    assert created.json()["location_ids"] == [seeded["branch_id"]]
    assert "password" not in created.text
    assert token_for(client, "new@example.com", "new-password-1")
    assert client.post(USERS, json=body, headers=admin_headers).status_code == 409
    unknown = {**body, "email": "b@example.com", "location_ids": [999]}
    assert client.post(USERS, json=unknown, headers=admin_headers).status_code == 404
    short = {**body, "email": "c@example.com", "password": "short"}
    assert client.post(USERS, json=short, headers=admin_headers).status_code == 422
    emails = [row["email"] for row in client.get(USERS, headers=admin_headers).json()]
    assert "b@example.com" not in emails


def test_only_admins_manage_users(client, operator_headers, viewer_headers, operator_id):
    for headers in (operator_headers, viewer_headers):
        assert client.get(USERS, headers=headers).status_code == 403
        assert client.post(USERS, json={}, headers=headers).status_code in (403, 422)
        path = f"{USERS}/{operator_id}"
        assert client.patch(path, json={"role": "admin"}, headers=headers).status_code == 403


def test_disabled_user_is_out(client, admin_headers, operator_headers, operator_id):
    path = f"{USERS}/{operator_id}"
    assert client.patch(path, json={"is_active": False}, headers=admin_headers).status_code == 200
    assert me(client, operator_headers) == 401
    client.patch(path, json={"is_active": True}, headers=admin_headers)
    assert me(client, operator_headers) == 401
    assert token_for(client, OPERATOR[0], OPERATOR[1])


def test_admin_resets_a_password(client, admin_headers, operator_headers, operator_id):
    path = f"{USERS}/{operator_id}"
    client.patch(path, json={"password": "reset-password-1"}, headers=admin_headers)
    assert me(client, operator_headers) == 401
    assert token_for(client, OPERATOR[0], "reset-password-1")


def test_admin_cannot_lock_themselves_out(client, admin_headers):
    own = client.get("/api/v1/auth/me", headers=admin_headers).json()["user_id"]
    for change in ({"is_active": False}, {"role": "viewer"}):
        response = client.patch(f"{USERS}/{own}", json=change, headers=admin_headers)
        assert response.status_code == 409


def test_change_own_password(client, operator_headers):
    path = "/api/v1/auth/password"
    body = {"current_password": "wrong", "new_password": "another-password"}
    assert client.post(path, json=body, headers=operator_headers).status_code == 403
    body["current_password"] = OPERATOR[1]
    assert client.post(path, json=body, headers=operator_headers).status_code == 204
    assert me(client, operator_headers) == 401
    assert token_for(client, OPERATOR[0], "another-password")


def test_guessing_the_current_password_is_stopped(client, operator_headers, monkeypatch):
    from retail_ops.identity import service

    monkeypatch.setattr(service, "verify_password", lambda *_: False)
    body = {"current_password": "wrong", "new_password": "another-password"}
    codes = [
        client.post("/api/v1/auth/password", json=body, headers=operator_headers).status_code
        for _ in range(service.MAX_FAILURES_PER_EMAIL + 1)
    ]
    assert codes == [403] * service.MAX_FAILURES_PER_EMAIL + [429]


def test_locations_take_one_query(client, admin_headers, engine):
    from sqlalchemy import event

    from retail_ops.core.db import session_scope
    from retail_ops.identity.service import AuthService

    def queries():
        log = []
        listener = (engine, "before_cursor_execute", lambda *args: log.append(args[2]))
        event.listen(*listener)
        with session_scope() as session:
            AuthService(session).users(100, 0)
        event.remove(*listener)
        return len(log)

    before = queries()
    for number in range(5):
        body = {"email": f"u{number}@example.com", "password": ADMIN[1], "role": "viewer"}
        client.post(USERS, json=body, headers=admin_headers)
    assert queries() == before


def test_empty_change_is_refused():
    with pytest.raises(ValueError):
        UserUpdate()
