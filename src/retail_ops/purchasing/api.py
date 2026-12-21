from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import Principal, require_roles
from .schemas import (
    OrderCloseRequest,
    OrderCreate,
    OrderLineRead,
    OrderRead,
    ReceiptLineRequest,
    ReceiptRead,
    ReceiptRequest,
    SupplierCreate,
    SupplierRead,
)
from .service import PurchasingService

router = APIRouter(prefix="/api/v1/purchasing", tags=["purchasing"])

read_access = require_roles("admin", "operator", "viewer")
write_access = require_roles("admin", "operator")
admin_only = require_roles("admin")


def _order(session: Session, order_id: int, principal: Principal):
    order = PurchasingService(session).order(order_id)
    principal.check_location(order.location_id)
    return order


def _order_read(order) -> OrderRead:
    return OrderRead(
        id=order.id,
        reference=order.reference,
        supplier_code=order.supplier.code,
        location_id=order.location_id,
        status=order.status,
        created_by=order.created_by,
        created_at=order.created_at,
        closed_by=order.closed_by,
        close_reason=order.close_reason,
        lines=[OrderLineRead.model_validate(line) for line in order.lines],
    )


@router.post("/suppliers", response_model=SupplierRead, status_code=201)
@transactional
def create_supplier(
    payload: SupplierCreate,
    session: Session = Depends(get_session),
    _: Principal = Depends(admin_only),
) -> SupplierRead:
    supplier = PurchasingService(session).create_supplier(payload.code, payload.name, payload.email)
    return SupplierRead.model_validate(supplier)


@router.get("/suppliers", response_model=list[SupplierRead])
def list_suppliers(
    session: Session = Depends(get_session),
    _: Principal = Depends(read_access),
) -> list[SupplierRead]:
    return [SupplierRead.model_validate(row) for row in PurchasingService(session).suppliers()]


@router.post("/orders", response_model=OrderRead, status_code=201)
@transactional
def create_order(
    payload: OrderCreate,
    session: Session = Depends(get_session),
    principal: Principal = Depends(write_access),
) -> OrderRead:
    principal.check_location(payload.location_id)
    order = PurchasingService(session).create_order(
        payload.supplier_id,
        payload.location_id,
        [line.model_dump() for line in payload.lines],
        principal.email,
    )
    return _order_read(order)


@router.get("/orders", response_model=list[OrderRead])
def list_orders(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> list[OrderRead]:
    orders = PurchasingService(session).orders(status, limit, principal.location_ids)
    return [_order_read(order) for order in orders]


@router.get("/orders/{order_id}", response_model=OrderRead)
def get_order(
    order_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> OrderRead:
    return _order_read(_order(session, order_id, principal))


@router.post("/orders/{order_id}/receipts", response_model=ReceiptRead, status_code=201)
@transactional
def receive_order(
    order_id: int,
    payload: ReceiptRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(write_access),
) -> ReceiptRead:
    _order(session, order_id, principal)
    receipt, order = PurchasingService(session).receive(
        order_id,
        [line.model_dump() for line in payload.lines],
        principal.email,
        payload.client_reference,
    )
    return ReceiptRead(
        reference=receipt.reference,
        order_reference=order.reference,
        order_status=order.status,
        received_lines=[ReceiptLineRequest(**line.model_dump()) for line in payload.lines],
    )


@router.post("/orders/{order_id}/close", response_model=OrderRead)
@transactional
def close_order(
    order_id: int,
    payload: OrderCloseRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(write_access),
) -> OrderRead:
    _order(session, order_id, principal)
    return _order_read(
        PurchasingService(session).close(order_id, payload.reason, principal.email)
    )


@router.post("/orders/{order_id}/cancel", response_model=OrderRead)
@transactional
def cancel_order(
    order_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(write_access),
) -> OrderRead:
    _order(session, order_id, principal)
    return _order_read(PurchasingService(session).cancel(order_id))

