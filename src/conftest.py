import os

import pytest

os.environ.setdefault("RETAIL_OPS_JWT_SECRET", "test-secret-value-for-the-suite-000")
os.environ.setdefault("RETAIL_OPS_ENVIRONMENT", "test")

POSTGRES_URL = os.environ.get("RETAIL_OPS_TEST_DATABASE_URL")

requires_postgres = pytest.mark.skipif(
    not POSTGRES_URL,
    reason="set RETAIL_OPS_TEST_DATABASE_URL to run this against PostgreSQL",
)

ADMIN = ("admin@example.com", "admin-password-1", "admin")
OPERATOR = ("operator@example.com", "operator-password-1", "operator")
VIEWER = ("viewer@example.com", "viewer-password-1", "viewer")


@pytest.fixture()
def engine(tmp_path):
    from retail_ops.analytics import models as analytics_models  # noqa: F401
    from retail_ops.catalog import models as catalog_models  # noqa: F401
    from retail_ops.core import db
    from retail_ops.core import models as core_models  # noqa: F401
    from retail_ops.finance import models as finance_models  # noqa: F401
    from retail_ops.fiscal import models as fiscal_models  # noqa: F401
    from retail_ops.identity import models as identity_models  # noqa: F401
    from retail_ops.inventory import models as inventory_models  # noqa: F401
    from retail_ops.pos import models as pos_models  # noqa: F401
    from retail_ops.purchasing import models as purchasing_models  # noqa: F401
    from retail_ops.transfers import models as transfers_models  # noqa: F401

    db.configure_engine(POSTGRES_URL or f"sqlite:///{tmp_path / 'test.db'}")
    db.Base.metadata.drop_all(bind=db.get_engine())
    db.Base.metadata.create_all(bind=db.get_engine())
    yield db.get_engine()
    db.Base.metadata.drop_all(bind=db.get_engine())


@pytest.fixture()
def seeded(engine):
    from retail_ops.catalog.service import CatalogService
    from retail_ops.core.db import session_scope
    from retail_ops.identity.service import AuthService

    with session_scope() as session:
        auth = AuthService(session)
        for email, password, role in (ADMIN, OPERATOR, VIEWER):
            auth.create_user(email, password, role)
        catalog = CatalogService(session)
        product = catalog.create_product("WTR-15", "Water 1.5 L", "unit", 500)
        warehouse = catalog.create_location("WH", "Central warehouse", "warehouse")
        branch = catalog.create_location("B1", "Branch 1", "branch")
        for email, _, _ in (OPERATOR, VIEWER):
            auth.set_locations(email, [warehouse.id, branch.id])
        return {"product_id": product.id, "warehouse_id": warehouse.id, "branch_id": branch.id}


@pytest.fixture()
def client(engine, seeded):
    from fastapi.testclient import TestClient

    from retail_ops.app import app

    with TestClient(app) as test_client:
        yield test_client


def token_for(client, email, password):
    response = client.post("/api/v1/auth/token", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture()
def admin_headers(client):
    return {"Authorization": f"Bearer {token_for(client, ADMIN[0], ADMIN[1])}"}


@pytest.fixture()
def operator_headers(client):
    return {"Authorization": f"Bearer {token_for(client, OPERATOR[0], OPERATOR[1])}"}


@pytest.fixture()
def viewer_headers(client):
    return {"Authorization": f"Bearer {token_for(client, VIEWER[0], VIEWER[1])}"}
