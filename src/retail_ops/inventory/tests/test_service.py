import pytest
from sqlalchemy import select

from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError, InsufficientStockError, NotFoundError
from retail_ops.inventory.models import StockMovement
from retail_ops.inventory.service import InventoryService


def test_ledger_sums_to_the_stock_level(engine, seeded):
    with session_scope() as session:
        service = InventoryService(session)
        service.receive(seeded["warehouse_id"], seeded["product_id"], 40, "PO-1", None, "tester")
        service.issue(seeded["warehouse_id"], seeded["product_id"], 15, "SO-1", None, "tester")

    with session_scope() as session:
        movements = session.scalars(select(StockMovement)).all()
        assert sum(m.quantity_delta for m in movements) == 25
        row = InventoryService(session).repo.stock_row(seeded["warehouse_id"], seeded["product_id"])
        assert row.quantity == 25


def test_issue_without_stock(engine, seeded):
    with session_scope() as session, pytest.raises(InsufficientStockError):
        InventoryService(session).issue(
            seeded["warehouse_id"], seeded["product_id"], 1, None, None, "tester"
        )

    with session_scope() as session:
        assert session.scalars(select(StockMovement)).all() == []


def test_duplicate_sku_raises_conflict(engine, seeded):
    with session_scope() as session, pytest.raises(ConflictError):
        CatalogService(session).create_product("WTR-15", "Water again", "unit")


def test_unknown_location_raises_not_found(engine, seeded):
    with session_scope() as session, pytest.raises(NotFoundError):
        InventoryService(session).receive(9999, seeded["product_id"], 1, None, None, "tester")


def test_negative_stock_is_blocked_by_the_database(engine, seeded):
    from sqlalchemy.exc import IntegrityError

    from retail_ops.inventory.models import StockLevel

    with session_scope() as session:
        row = InventoryService(session).repo.stock_row(
            seeded["warehouse_id"], seeded["product_id"]
        )
        assert row is None
        session.add(
            StockLevel(location_id=seeded["warehouse_id"], product_id=seeded["product_id"], quantity=-1)
        )
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()


def test_adjustment_moves_the_balance_and_the_ledger(engine, seeded):
    with session_scope() as session:
        inventory = InventoryService(session)
        inventory.receive(seeded["warehouse_id"], seeded["product_id"], 10, None, None, "tester")
        movement, row = inventory.adjust(
            seeded["warehouse_id"], seeded["product_id"], -3, "three cartons damaged", "tester"
        )
        assert movement.reason == "adjustment"
        assert movement.quantity_delta == -3
        assert movement.note == "three cartons damaged"
        assert row.quantity == 7

    with session_scope() as session:
        movements = session.scalars(select(StockMovement)).all()
        assert sum(m.quantity_delta for m in movements) == 7


def test_adjustment_needs_a_note(engine, seeded):
    from retail_ops.core.errors import ValidationError

    with session_scope() as session, pytest.raises(ValidationError):
        InventoryService(session).adjust(
            seeded["warehouse_id"], seeded["product_id"], 1, "   ", "tester"
        )


def test_adjustment_below_zero_writes_nothing(engine, seeded):
    with session_scope() as session:
        inventory = InventoryService(session)
        inventory.receive(seeded["warehouse_id"], seeded["product_id"], 2, None, None, "tester")
        with pytest.raises(InsufficientStockError):
            inventory.adjust(seeded["warehouse_id"], seeded["product_id"], -3, "stock count", "tester")

    with session_scope() as session:
        movements = session.scalars(select(StockMovement)).all()
        assert [m.quantity_delta for m in movements] == [2]


def test_reconciliation_finds_wrong_balance(engine, seeded):
    with session_scope() as session:
        inventory = InventoryService(session)
        inventory.receive(seeded["warehouse_id"], seeded["product_id"], 10, None, None, "tester")
        inventory.issue(seeded["warehouse_id"], seeded["product_id"], 4, None, None, "tester")
        assert inventory.reconciliation(None) == {"checked": 1, "discrepancies": []}

    with session_scope() as session:
        row = InventoryService(session).repo.stock_row(
            seeded["warehouse_id"], seeded["product_id"]
        )
        row.quantity = 9

    with session_scope() as session:
        report = InventoryService(session).reconciliation(None)
    assert report["checked"] == 1
    assert report["discrepancies"] == [
        {
            "location_id": seeded["warehouse_id"],
            "product_id": seeded["product_id"],
            "ledger_quantity": 6,
            "balance_quantity": 9,
        }
    ]


def test_reconciliation_finds_missing_movements(engine, seeded):
    from retail_ops.inventory.models import StockLevel

    with session_scope() as session:
        session.add(
            StockLevel(
                location_id=seeded["warehouse_id"], product_id=seeded["product_id"], quantity=3
            )
        )

    with session_scope() as session:
        report = InventoryService(session).reconciliation(seeded["warehouse_id"])
    assert report["checked"] == 1
    assert report["discrepancies"][0]["ledger_quantity"] == 0
    assert report["discrepancies"][0]["balance_quantity"] == 3
