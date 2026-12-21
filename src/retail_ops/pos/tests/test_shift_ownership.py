import pytest
from sqlalchemy.exc import IntegrityError

from conftest import requires_postgres
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ForbiddenError
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.models import Shift
from retail_ops.pos.service import PosService


def stock_branch(client, headers, seeded, quantity=10):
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


def test_admin_closes_other_shift(client, operator_headers, seeded):
    shift = client.post(
        "/api/v1/pos/shifts",
        json={"location_id": seeded["branch_id"], "opening_float_minor": 10000},
        headers=operator_headers,
    ).json()

    other = client.post(
        "/api/v1/auth/token",
        data={"username": "admin@example.com", "password": "admin-password-1"},
    )
    assert other.status_code == 200

    from conftest import ADMIN, token_for

    admin_token = token_for(client, ADMIN[0], ADMIN[1])
    refused = client.post(
        f"/api/v1/pos/shifts/{shift['id']}/close",
        json={"closing_count_minor": 10000},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert refused.status_code == 422

    response = client.post(
        f"/api/v1/pos/shifts/{shift['id']}/close",
        json={"closing_count_minor": 10000, "reason": "cashier left early"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    closed = response.json()["shift"]
    assert closed["status"] == "closed"
    assert closed["closed_by"] == "admin@example.com"
    assert closed["override_by"] == "admin@example.com"
    assert closed["override_reason"] == "cashier left early"
    assert closed["override_at"] is not None


def test_operator_cannot_close_other_shift(client, operator_headers, seeded):
    shift = client.post(
        "/api/v1/pos/shifts",
        json={"location_id": seeded["branch_id"], "opening_float_minor": 0},
        headers=operator_headers,
    ).json()

    from retail_ops.core.db import session_scope
    from retail_ops.identity.service import AuthService

    with session_scope() as session:
        AuthService(session).create_user("second@example.com", "second-password-1", "operator")

    second = client.post(
        "/api/v1/auth/token",
        data={"username": "second@example.com", "password": "second-password-1"},
    ).json()["access_token"]

    response = client.post(
        f"/api/v1/pos/shifts/{shift['id']}/close",
        json={"closing_count_minor": 0},
        headers={"Authorization": f"Bearer {second}"},
    )
    assert response.status_code == 403
    assert response.json()["error"] == "forbidden"


def test_sale_on_other_shift(client, operator_headers, seeded):
    stock_branch(client, operator_headers, seeded)
    shift = client.post(
        "/api/v1/pos/shifts",
        json={"location_id": seeded["branch_id"], "opening_float_minor": 0},
        headers=operator_headers,
    ).json()

    from conftest import ADMIN, token_for

    admin_token = token_for(client, ADMIN[0], ADMIN[1])
    response = client.post(
        "/api/v1/pos/sales",
        json={
            "shift_id": shift["id"],
            "lines": [{"product_id": seeded["product_id"], "quantity": 1}],
            "payments": [{"method": "cash", "amount_minor": 500}],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 403


def test_service_sale_on_other_shift(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 5, None, None, "tester"
        )
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "owner@example.com", 0)
        with pytest.raises(ForbiddenError):
            pos.create_sale(
                shift.id,
                [{"product_id": seeded["product_id"], "quantity": 1}],
                [{"method": "cash", "amount_minor": 500}],
                "someone-else@example.com",
            )


def test_open_shift_unique_index(engine, seeded):
    with session_scope() as session:
        session.add(
            Shift(location_id=seeded["branch_id"], cashier_email="cashier@example.com", opening_float_minor=0)
        )
        session.flush()

    with session_scope() as session:
        session.add(
            Shift(location_id=seeded["branch_id"], cashier_email="cashier@example.com", opening_float_minor=0)
        )
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_open_shift_after_close(engine, seeded):
    with session_scope() as session:
        pos = PosService(session)
        first = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        pos.close_shift(first.id, 0, "cashier@example.com", "operator")

    with session_scope() as session:
        second = PosService(session).open_shift(seeded["branch_id"], "cashier@example.com", 0)
        assert second.status == "open"


@requires_postgres
def test_concurrent_shift_open(engine, seeded):
    from concurrent.futures import ThreadPoolExecutor

    def open_shift():
        from retail_ops.core.db import session_scope
        from retail_ops.core.errors import ConflictError
        from retail_ops.pos.service import PosService

        try:
            with session_scope() as session:
                PosService(session).open_shift(seeded["branch_id"], "race@example.com", 0)
                return "opened"
        except ConflictError:
            return "refused"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: open_shift(), range(2)))

    assert sorted(results) == ["opened", "refused"]

