import pytest

from retail_ops.core.db import session_scope
from retail_ops.core.errors import (
    ConflictError,
    InsufficientStockError,
    NotFoundError,
    ValidationError,
)
from retail_ops.inventory.service import InventoryService
from retail_ops.transfers.service import TransferService


def test_transfer_needs_a_line(engine, seeded):
    with session_scope() as session, pytest.raises(ValidationError):
        TransferService(session).create(
            seeded["branch_id"], seeded["warehouse_id"], [], "tester"
        )


def test_unknown_product_is_rejected(engine, seeded):
    with session_scope() as session, pytest.raises(NotFoundError):
        TransferService(session).create(
            seeded["branch_id"], seeded["warehouse_id"], [{"product_id": 999, "quantity": 1}], "tester"
        )


def test_dispatch_without_stock(engine, seeded):
    from sqlalchemy import select

    from retail_ops.inventory.models import StockMovement

    with session_scope() as session:
        service = TransferService(session)
        transfer = service.create(
            seeded["branch_id"], seeded["warehouse_id"], [{"product_id": seeded["product_id"], "quantity": 3}], "tester"
        )
        with pytest.raises(InsufficientStockError):
            service.dispatch(transfer.id, "tester")

    with session_scope() as session:
        assert session.scalars(select(StockMovement)).all() == []


def test_full_cycle_leaves_the_ledger_balanced(engine, seeded):
    from sqlalchemy import select

    from retail_ops.inventory.models import StockMovement

    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 12, None, None, "tester")
        service = TransferService(session)
        transfer = service.create(
            seeded["branch_id"], seeded["warehouse_id"], [{"product_id": seeded["product_id"], "quantity": 5}], "tester"
        )
        service.dispatch(transfer.id, "tester")
        service.receive(transfer.id, "tester")

    with session_scope() as session:
        movements = session.scalars(select(StockMovement)).all()
        assert sum(m.quantity_delta for m in movements) == 12
        branch = InventoryService(session).repo.stock_row(seeded["branch_id"], seeded["product_id"])
        warehouse = InventoryService(session).repo.stock_row(seeded["warehouse_id"], seeded["product_id"])
        assert branch.quantity == 7
        assert warehouse.quantity == 5


def test_transfer_in_a_single_location_is_refused(engine, seeded):
    with session_scope() as session, pytest.raises(ValidationError):
        TransferService(session).create(
            seeded["branch_id"], seeded["branch_id"], [{"product_id": seeded["product_id"], "quantity": 1}], "tester"
        )


def test_cancelling_a_dispatched_transfer_is_refused(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 4, None, None, "tester")
        service = TransferService(session)
        transfer = service.create(
            seeded["branch_id"], seeded["warehouse_id"], [{"product_id": seeded["product_id"], "quantity": 2}], "tester"
        )
        service.dispatch(transfer.id, "tester")
        with pytest.raises(ConflictError):
            service.cancel(transfer.id)



def test_receive_after_product_is_discontinued(engine, seeded):
    from retail_ops.catalog.service import CatalogService

    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 5, None, None, "t"
        )
        transfers = TransferService(session)
        line = [{"product_id": seeded["product_id"], "quantity": 5}]
        transfer = transfers.create(seeded["branch_id"], seeded["warehouse_id"], line, "t")
        transfers.dispatch(transfer.id, "t")
        CatalogService(session).require_product(seeded["product_id"]).is_active = False
        assert transfers.receive(transfer.id, "t").status == "done"
