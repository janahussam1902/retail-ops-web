import pytest

from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError, ValidationError
from retail_ops.inventory.service import InventoryService
from retail_ops.purchasing.service import PurchasingService


def ordered_line(seeded, quantity=10):
    with session_scope() as session:
        service = PurchasingService(session)
        supplier = service.create_supplier("SUP-1", "Delta Foods", None)
        order = service.create_order(
            supplier.id,
            seeded["warehouse_id"],
            [{"product_id": seeded["product_id"], "quantity": quantity, "unit_cost_minor": 250}],
            "tester",
        )
        return order.id, order.lines[0].id


def test_concurrent_receipt(engine, seeded):
    order_id, line_id = ordered_line(seeded)

    with session_scope() as first:
        stale = PurchasingService(first).order(order_id)
        assert stale.lines[0].quantity_received == 0

        with session_scope() as second:
            PurchasingService(second).receive(
                order_id, [{"order_line_id": line_id, "quantity": 10}], "second"
            )

        with pytest.raises((ConflictError, ValidationError)):
            PurchasingService(first).receive(
                order_id, [{"order_line_id": line_id, "quantity": 10}], "first"
            )

    with session_scope() as session:
        order = PurchasingService(session).order(order_id)
        assert order.lines[0].quantity_received == 10
        assert order.status == "received"
        stock = InventoryService(session).repo.stock_row(seeded["warehouse_id"], seeded["product_id"])
        assert stock.quantity == 10
