import pytest

from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError, NotFoundError, ValidationError
from retail_ops.purchasing.service import PurchasingService


def make_supplier(session, code="SUP-1"):
    return PurchasingService(session).create_supplier(code, "Delta Foods", None)


def test_unknown_supplier_is_rejected(engine, seeded):
    with session_scope() as session, pytest.raises(NotFoundError):
        PurchasingService(session).create_order(
            999, seeded["warehouse_id"], [{"product_id": seeded["product_id"], "quantity": 1}], "tester"
        )


def test_order_needs_a_line(engine, seeded):
    with session_scope() as session:
        supplier = make_supplier(session)
        with pytest.raises(ValidationError):
            PurchasingService(session).create_order(
                supplier.id, seeded["warehouse_id"], [], "tester"
            )


def test_unknown_product_is_rejected(engine, seeded):
    with session_scope() as session:
        supplier = make_supplier(session)
        with pytest.raises(NotFoundError):
            PurchasingService(session).create_order(
                supplier.id, seeded["warehouse_id"], [{"product_id": 999, "quantity": 1}], "tester"
            )


def test_receipt_updates_the_line_and_the_order_status(engine, seeded):
    with session_scope() as session:
        service = PurchasingService(session)
        supplier = make_supplier(session)
        order = service.create_order(
            supplier.id,
            seeded["warehouse_id"],
            [{"product_id": seeded["product_id"], "quantity": 5, "unit_cost_minor": 250}],
            "tester",
        )
        line_id = order.lines[0].id
        receipt, updated = service.receive(order.id, [{"order_line_id": line_id, "quantity": 5}], "tester")
        assert receipt.reference == "GR-000001"
        assert updated.status == "received"
        assert updated.lines[0].quantity_received == 5


def test_cancelled_order_cannot_be_received(engine, seeded):
    with session_scope() as session:
        service = PurchasingService(session)
        supplier = make_supplier(session)
        order = service.create_order(
            supplier.id,
            seeded["warehouse_id"],
            [{"product_id": seeded["product_id"], "quantity": 2}],
            "tester",
        )
        service.cancel(order.id)
        with pytest.raises(ConflictError):
            service.receive(order.id, [{"order_line_id": order.lines[0].id, "quantity": 1}], "tester")

