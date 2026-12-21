import pytest

from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError
from retail_ops.fiscal.models import FiscalDocument, PosDevice
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService


def register_device(session, location_id):
    device = PosDevice(
        location_id=location_id,
        serial_number="POS-1",
        model_framework="2.0",
        os_version="14",
        status="active",
        next_sequence=1,
    )
    session.add(device)
    session.flush()
    return device


def sell(session, seeded, quantity=1):
    InventoryService(session).receive(
        seeded["branch_id"], seeded["product_id"], 50, None, None, "tester"
    )
    pos = PosService(session)
    shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
    return pos.create_sale(
        shift.id,
        [{"product_id": seeded["product_id"], "quantity": quantity}],
        [{"method": "cash", "amount_minor": 500}],
        "cashier@example.com",
    )


def test_sale_creates_document(engine, seeded):
    with session_scope() as session:
        register_device(session, seeded["branch_id"])
        sale = sell(session, seeded)
        document = session.query(FiscalDocument).filter_by(sale_id=sale.id).one()
        assert document.sequence_no == 1
        assert document.previous_uuid is None
        assert document.state == "pending"
        assert len(document.uuid) == 64


def test_documents_are_chained(engine, seeded):
    with session_scope() as session:
        device = register_device(session, seeded["branch_id"])
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 50, None, None, "tester"
        )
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
        one = session.query(FiscalDocument).filter_by(sale_id=first.id).one()
        two = session.query(FiscalDocument).filter_by(sale_id=second.id).one()
        assert two.sequence_no == 2
        assert two.previous_uuid == one.uuid
        assert device.last_uuid == two.uuid


def test_shadow_mode_without_device(engine, seeded):
    with session_scope() as session:
        sale = sell(session, seeded)
        assert session.query(FiscalDocument).filter_by(sale_id=sale.id).count() == 0


def test_sale_refused_when_document_fails(engine, seeded):
    from retail_ops.inventory.models import StockMovement
    from retail_ops.pos.models import Sale, SaleLine

    with session_scope() as session:
        register_device(session, seeded["branch_id"])

    from retail_ops.pos import service as pos_service

    original = pos_service.write_document

    def explode(*args, **kwargs):
        raise RuntimeError("boom")

    pos_service.write_document = explode
    try:
        with pytest.raises(ConflictError), session_scope() as session:
            sell(session, seeded)
    finally:
        pos_service.write_document = original

    with session_scope() as session:
        assert session.query(Sale).count() == 0
        assert session.query(SaleLine).count() == 0
        assert session.query(StockMovement).count() == 0
        assert session.query(FiscalDocument).count() == 0
