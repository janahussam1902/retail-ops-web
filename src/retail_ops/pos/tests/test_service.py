import pytest

from retail_ops.core.db import session_scope
from retail_ops.core.errors import (
    ConflictError,
    InsufficientStockError,
    ValidationError,
)
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService


def test_reference_numbers_increase_per_location(engine, seeded):
    with session_scope() as session:
        inventory = InventoryService(session)
        inventory.receive(seeded["branch_id"], seeded["product_id"], 10, None, None, "tester")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        first = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        second = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "card", "amount_minor": 500}],
            "cashier@example.com",
        )
        assert first.reference.endswith("000001")
        assert second.reference.endswith("000002")


def test_failed_sale_is_rolled_back(engine, seeded):
    from sqlalchemy import select

    from retail_ops.pos.models import Sale

    with session_scope() as session:
        inventory = InventoryService(session)
        inventory.receive(seeded["branch_id"], seeded["product_id"], 1, None, None, "tester")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        with pytest.raises(InsufficientStockError):
            pos.create_sale(
                shift.id,
                [{"product_id": seeded["product_id"], "quantity": 2}],
                [{"method": "cash", "amount_minor": 1000}],
                "cashier@example.com",
            )

    with session_scope() as session:
        assert session.scalars(select(Sale)).all() == []


def test_product_without_a_price_cannot_be_sold(engine, seeded):
    from retail_ops.catalog.service import CatalogService

    with session_scope() as session:
        catalog = CatalogService(session)
        free = catalog.create_product("FREE-1", "Sample", "unit")
        inventory = InventoryService(session)
        inventory.receive(seeded["branch_id"], free.id, 5, None, None, "tester")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        with pytest.raises(ConflictError):
            pos.create_sale(
                shift.id,
                [{"product_id": free.id, "quantity": 1}],
                [{"method": "cash", "amount_minor": 100}],
                "cashier@example.com",
            )


def test_two_open_shifts_for_one_cashier_are_refused(engine, seeded):
    with session_scope() as session:
        pos = PosService(session)
        pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        with pytest.raises(ConflictError):
            pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)


def test_empty_sale_is_refused(engine, seeded):
    with session_scope() as session:
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        with pytest.raises(ValidationError):
            pos.create_sale(shift.id, [], [{"method": "cash", "amount_minor": 100}], "c@example.com")



def test_sale_numbers_are_kept_per_branch(engine, seeded):
    from retail_ops.catalog.service import CatalogService

    with session_scope() as session:
        catalog = CatalogService(session)
        second = catalog.create_location("B2", "Branch 2", "branch")
        inventory = InventoryService(session)
        for location_id in (seeded["branch_id"], second.id):
            inventory.receive(location_id, seeded["product_id"], 5, None, None, "tester")
        pos = PosService(session)
        first = pos.open_shift(seeded["branch_id"], "a@example.com", 0)
        other = pos.open_shift(second.id, "b@example.com", 0)
        line = [{"product_id": seeded["product_id"], "quantity": 1}]
        cash = [{"method": "cash", "amount_minor": 500}]
        one = pos.create_sale(first.id, line, cash, "a@example.com")
        two = pos.create_sale(other.id, line, cash, "b@example.com")
        three = pos.create_sale(first.id, line, cash, "a@example.com")

    assert one.reference == "B1-000001"
    assert two.reference == "B2-000001"
    assert three.reference == "B1-000002"


def test_failed_sale_keeps_number(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 3, None, None, "tester"
        )
        shift = PosService(session).open_shift(seeded["branch_id"], "c@example.com", 0)
        shift_id = shift.id

    with pytest.raises(InsufficientStockError), session_scope() as session:
        PosService(session).create_sale(
            shift_id,
            [
                {"product_id": seeded["product_id"], "quantity": 2},
                {"product_id": seeded["product_id"], "quantity": 2},
            ],
            [{"method": "cash", "amount_minor": 2000}],
            "c@example.com",
        )

    with session_scope() as session:
        sale = PosService(session).create_sale(
            shift_id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "c@example.com",
        )
        assert sale.reference == "B1-000001"


def test_client_reference_is_unique(engine, seeded):
    from sqlalchemy import select

    from retail_ops.pos.models import Sale

    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 10, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        first = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
            "till-1-0007",
        )
        second = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
            "till-1-0007",
        )
        assert first.id == second.id

    with session_scope() as session:
        assert len(session.scalars(select(Sale)).all()) == 1
        stock = InventoryService(session).repo.stock_row(seeded["branch_id"], seeded["product_id"])
        assert stock.quantity == 9


def test_number_not_reused(engine, seeded):
    from sqlalchemy import delete, select

    from retail_ops.pos.models import Sale

    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 10, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        first = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        second = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        assert second.reference == "B1-000002"

    with session_scope() as session:
        from retail_ops.pos.models import Payment, SaleLine

        sale = session.scalar(select(Sale).where(Sale.reference == second.reference))
        session.execute(delete(Payment).where(Payment.sale_id == sale.id))
        session.execute(delete(SaleLine).where(SaleLine.sale_id == sale.id))
        session.execute(delete(Sale).where(Sale.id == sale.id))

    with session_scope() as session:
        third = PosService(session).create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        assert third.reference == "B1-000003"
        assert first.reference == "B1-000001"


def test_numbering_two_branches(engine, seeded):
    from retail_ops.catalog.service import CatalogService

    with session_scope() as session:
        second_branch = CatalogService(session).create_location("B2", "Branch 2", "branch")
        inventory = InventoryService(session)
        for location_id in (seeded["branch_id"], second_branch.id):
            inventory.receive(location_id, seeded["product_id"], 5, None, None, "t")
        pos = PosService(session)
        first_shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        second_shift = pos.open_shift(second_branch.id, "cashier@example.com", 0)
        first = pos.create_sale(
            first_shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        second = pos.create_sale(
            second_shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        assert first.reference == "B1-000001"
        assert second.reference == "B2-000001"


def test_void_returns_stock(engine, seeded):
    from sqlalchemy import select

    from retail_ops.inventory.models import StockMovement
    from retail_ops.pos.models import Sale

    with session_scope() as session:
        inventory = InventoryService(session)
        inventory.receive(seeded["branch_id"], seeded["product_id"], 5, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        sale = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 2}],
            [{"method": "cash", "amount_minor": 1000}],
            "cashier@example.com",
        )
        voided = pos.void_sale(sale.id, "customer changed their mind", "manager@example.com")
        assert voided.voided_by == "manager@example.com"
        assert voided.void_reason == "customer changed their mind"
        assert voided.voided_at is not None

    with session_scope() as session:
        stock = InventoryService(session).repo.stock_row(seeded["branch_id"], seeded["product_id"])
        assert stock.quantity == 5
        movements = session.scalars(select(StockMovement).order_by(StockMovement.id)).all()
        assert [m.reason for m in movements] == ["receipt", "sale", "sale_void"]
        assert sum(m.quantity_delta for m in movements) == 5
        assert movements[2].reference == sale.reference
        assert len(session.scalars(select(Sale)).all()) == 1


def test_void_twice(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 5, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        sale = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        pos.void_sale(sale.id, "wrong item", "manager@example.com")
        with pytest.raises(ConflictError):
            pos.void_sale(sale.id, "wrong item again", "manager@example.com")


def test_void_after_shift_closed(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 5, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        sale = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        pos.close_shift(shift.id, 500, "cashier@example.com", "cashier")
        with pytest.raises(ConflictError):
            pos.void_sale(sale.id, "too late", "manager@example.com")


def test_close_shift_with_void(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 10, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 10000)
        kept = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 2}],
            [{"method": "cash", "amount_minor": 1000}],
            "cashier@example.com",
        )
        voided = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 2}],
            [{"method": "cash", "amount_minor": 1000}],
            "cashier@example.com",
        )
        pos.void_sale(voided.id, "rang twice", "manager@example.com")
        assert kept.voided_at is None

        closed, totals = pos.close_shift(shift.id, 11000, "cashier@example.com", "cashier")
        assert totals["cash_sales_minor"] == 2000
        assert totals["cash_voided_minor"] == 1000
        assert totals["refunds_minor"] == 1000
        assert closed.variance_minor == 0


def test_sale_at_branch_with_longest_code(engine, seeded):
    from retail_ops.catalog.service import CatalogService

    code = "B" * 32
    with session_scope() as session:
        branch = CatalogService(session).create_location(code, "Long code", "branch")
        InventoryService(session).receive(branch.id, seeded["product_id"], 5, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(branch.id, "cashier@example.com", 0)
        sale = pos.create_sale(
            shift.id,
            [{"product_id": seeded["product_id"], "quantity": 1}],
            [{"method": "cash", "amount_minor": 500}],
            "cashier@example.com",
        )
        assert sale.reference == f"{code}-000001"
