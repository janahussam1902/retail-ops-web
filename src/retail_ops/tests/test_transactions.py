from fastapi.testclient import TestClient

from retail_ops.app import app
from retail_ops.core import db
from retail_ops.core.security import create_access_token


def test_commit_failure_returns_500(engine, seeded, monkeypatch):
    def failing_commit(self):
        raise RuntimeError("commit refused by the database")

    monkeypatch.setattr(db.Session, "commit", failing_commit)
    token, _ = create_access_token(subject="admin@example.com", role="admin", user_id=1)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/api/v1/stock/receipts",
            json={
                "client_reference": "move-1", "note": "stock count",
                "location_id": seeded["warehouse_id"],
                "product_id": seeded["product_id"],
                "quantity": 5,
            },
            headers={"Authorization": f"Bearer {token}"},
        )
    assert response.status_code == 500


def test_write_routes_commit_before_response():
    from retail_ops.app import create_app

    def walk(routes):
        for route in routes:
            nested = getattr(route, "original_router", None) or getattr(route, "router", None)
            if nested is not None:
                yield from walk(nested.routes)
            elif getattr(route, "methods", None):
                yield route

    writes = [
        route
        for route in walk(create_app().routes)
        if route.methods & {"POST", "PUT", "PATCH", "DELETE"}
    ]
    assert len(writes) > 10
    missing = [
        route.path
        for route in writes
        if not hasattr(route.endpoint, "__wrapped__")
    ]
    assert missing == []
