import pytest

from conftest import ADMIN, token_for
from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError, ValidationError
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService


def sold(seeded, quantity=3, payments=None):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 10, None, None, "tester"
        )
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        sale = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": quantity}],
            payments or [{"method": "cash", "amount_minor": 1500}],
            "cashier@example.com",
        )
        return shift.id, sale.id


def test_concurrent_void(engine, seeded):
    _, sale_id = sold(seeded)

    with session_scope() as first:
        stale = PosService(first).sale(sale_id)
        assert stale.voided_at is None

        with session_scope() as second:
            PosService(second).void_sale(sale_id, "rang twice", "manager@example.com")

        with pytest.raises(ConflictError):
            PosService(first).void_sale(sale_id, "rang twice", "manager@example.com")

    with session_scope() as session:
        stock = InventoryService(session).repo.stock_row(
            seeded["branch_id"], seeded["product_id"]
        )
        assert stock.quantity == 10


SPLIT = [
    {"method": "cash", "amount_minor": 1000},
    {"method": "card", "amount_minor": 500},
]


@pytest.mark.parametrize(
    "payments, refund_card, expected",
    [
        ([{"method": "cash", "amount_minor": 1500}], None, (1500, 0)),
        ([{"method": "card", "amount_minor": 1500}], None, (0, 1500)),
        ([{"method": "card", "amount_minor": 1500}], 0, (1500, 0)),
        (SPLIT, None, (1000, 500)),
        (SPLIT, 200, (1300, 200)),
    ],
)
def test_void_refund(client, admin_headers, seeded, payments, refund_card, expected):
    shift_id, sale_id = sold(seeded, payments=payments)
    body = {"reason": "wrong item"}
    if refund_card is not None:
        body["refund_card_minor"] = refund_card
    path = f"/api/v1/pos/sales/{sale_id}/void"
    voided = client.post(path, json=body, headers=admin_headers).json()
    cash, _ = expected
    assert (voided["refund_cash_minor"], voided["refund_card_minor"]) == expected

    cash_in = sum(p["amount_minor"] for p in payments if p["method"] == "cash")
    closed = client.post(
        f"/api/v1/pos/shifts/{shift_id}/close",
        json={"closing_count_minor": 0, "reason": "end of day"},
        headers=admin_headers,
    ).json()
    assert closed["cash_sales_minor"] == closed["cash_voided_minor"] == cash_in
    assert closed["refunds_minor"] == cash
    assert closed["expected_cash_minor"] == cash_in - cash


def test_void_commit_failure(engine, seeded):
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import Session

    from retail_ops.app import app

    _, sale_id = sold(seeded)
    strict = TestClient(app, raise_server_exceptions=False)
    token = token_for(strict, ADMIN[0], ADMIN[1])

    def refuse(self):
        raise RuntimeError("the commit is refused")

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(Session, "commit", refuse)
    try:
        response = strict.post(
            f"/api/v1/pos/sales/{sale_id}/void",
            json={"reason": "rang twice"},
            headers={"Authorization": f"Bearer {token}"},
        )
    finally:
        monkeypatch.undo()

    assert response.status_code == 500
    with session_scope() as session:
        assert PosService(session).sale(sale_id).voided_at is None


def test_overlapping_sales(engine, seeded):
    from sqlalchemy import func, select

    from retail_ops.inventory.models import StockMovement

    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 50, None, None, "tester"
        )
        shift = PosService(session).open_shift(seeded["branch_id"], "cashier@example.com", 0)
        shift_id = shift.id

    with session_scope() as first:
        with session_scope() as second:
            PosService(second).create_sale(
                shift_id,
                [{"product_id": seeded["product_id"], "quantity": 1}],
                [{"method": "cash", "amount_minor": 500}],
                "cashier@example.com",
            )
        PosService(first).create_sale(
            shift_id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )

    with session_scope() as session:
        row = InventoryService(session).repo.stock_row(
            seeded["branch_id"], seeded["product_id"]
        )
        ledger = session.scalar(
            select(func.coalesce(func.sum(StockMovement.quantity_delta), 0)).where(
                StockMovement.location_id == seeded["branch_id"],
                StockMovement.product_id == seeded["product_id"],
            )
        )
        assert row.quantity == ledger


def test_card_refund_is_capped(engine, seeded):
    _, sale_id = sold(seeded, payments=SPLIT)
    with pytest.raises(ValidationError), session_scope() as session:
        PosService(session).void_sale(sale_id, "wrong item", "m@example.com", 501)


def test_partial_refund_is_refused(client, admin_headers, seeded):
    _, sale_id = sold(seeded)
    response = client.post(
        f"/api/v1/pos/sales/{sale_id}/void",
        json={"reason": "wrong item", "refund_minor": 500},
        headers=admin_headers,
    )
    assert response.status_code == 422
    with session_scope() as session:
        assert PosService(session).sale(sale_id).voided_at is None


def test_expected_cash_after_void(client, admin_headers, seeded):
    shift_id, sale_id = sold(seeded, payments=[{"method": "cash", "amount_minor": 2000}])
    response = client.post(
        f"/api/v1/pos/sales/{sale_id}/void", json={"reason": "wrong item"}, headers=admin_headers
    )
    assert response.status_code == 200, response.text
    body = client.post(
        f"/api/v1/pos/shifts/{shift_id}/close",
        json={"closing_count_minor": 0, "reason": "end of day"},
        headers=admin_headers,
    ).json()
    assert (body["refunds_minor"], body["expected_cash_minor"], body["variance_minor"]) == (
        1500,
        0,
        0,
    )


def test_void_after_product_is_discontinued(engine, seeded):
    _, sale_id = sold(seeded)
    with session_scope() as session:
        CatalogService(session).require_product(seeded["product_id"]).is_active = False
    with session_scope() as session:
        PosService(session).void_sale(sale_id, "wrong item", "m@example.com")
        stock = InventoryService(session).repo.stock_row(
            seeded["branch_id"], seeded["product_id"]
        )
        assert stock.quantity == 10
