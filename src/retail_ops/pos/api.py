from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import Principal, require_roles
from ..fiscal.service import FiscalService
from ..fiscal.writer import printed_receipt
from .returns import ReturnService
from .schemas import (
    PaymentRead,
    ReturnRead,
    ReturnRequest,
    SaleCreateRequest,
    SaleFilters,
    SaleLineRead,
    SaleRead,
    SaleVoidRequest,
)
from .service import PosService
from .shift_schemas import (
    CashMoveRead,
    CashMoveRequest,
    ShiftCloseRequest,
    ShiftCloseResult,
    ShiftFilters,
    ShiftOpenRequest,
    ShiftRead,
    TillDeviceRead,
)

router = APIRouter(prefix="/api/v1/pos", tags=["pos"])

read_access = require_roles("admin", "operator", "viewer")
cashier_access = require_roles("admin", "operator")
manager_access = require_roles("admin")


def _sale_read(service: PosService, sale) -> SaleRead:
    return SaleRead(
        id=sale.id,
        reference=sale.reference,
        client_reference=sale.client_reference,
        shift_id=sale.shift_id,
        location_id=sale.location_id,
        cashier_email=sale.cashier_email,
        total_minor=sale.total_minor,
        currency=sale.currency,
        change_minor=service.change_minor(sale),
        voided_at=sale.voided_at,
        voided_by=sale.voided_by,
        void_reason=sale.void_reason,
        refund_cash_minor=sale.refund_cash_minor,
        refund_card_minor=sale.refund_card_minor,
        created_at=sale.created_at,
        lines=[SaleLineRead.model_validate(line) for line in sale.lines],
        payments=[PaymentRead.model_validate(payment) for payment in sale.payments],
    )


@router.get("/devices", response_model=list[TillDeviceRead])
def till_devices(
    location_id: int = Query(gt=0),
    session: Session = Depends(get_session),
    principal: Principal = Depends(cashier_access),
) -> list[TillDeviceRead]:
    principal.check_location(location_id)
    devices = FiscalService(session).devices(location_id)
    return [TillDeviceRead.model_validate(row) for row in devices if row.status == "active"]


@router.post("/shifts", response_model=ShiftRead, status_code=201)
@transactional
def open_shift(
    payload: ShiftOpenRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(cashier_access),
) -> ShiftRead:
    principal.check_location(payload.location_id)
    shift = PosService(session).open_shift(
        payload.location_id, principal.email, payload.opening_float_minor, payload.device_id
    )
    return ShiftRead.model_validate(shift)


@router.get(
    "/shifts", response_model=list[ShiftRead], dependencies=[Depends(manager_access)]
)
def list_shifts(
    filters: Annotated[ShiftFilters, Query()],
    session: Session = Depends(get_session),
) -> list[ShiftRead]:
    return [ShiftRead.model_validate(row) for row in PosService(session).shifts(filters)]


@router.get("/shifts/current", response_model=ShiftRead | None)
def current_shift(
    location_id: int = Query(gt=0),
    session: Session = Depends(get_session),
    principal: Principal = Depends(cashier_access),
) -> ShiftRead | None:
    shift = PosService(session).current_shift(location_id, principal.email)
    return ShiftRead.model_validate(shift) if shift is not None else None


@router.post("/shifts/{shift_id}/close", response_model=ShiftCloseResult)
@transactional
def close_shift(
    shift_id: int,
    payload: ShiftCloseRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(cashier_access),
) -> ShiftCloseResult:
    service = PosService(session)
    principal.check_location(service.shift(shift_id).location_id)
    shift, totals = service.close_shift(
        shift_id, payload.closing_count_minor, principal.email, principal.role, payload.reason
    )
    return ShiftCloseResult(
        shift=ShiftRead.model_validate(shift),
        expected_cash_minor=shift.expected_cash_minor,
        variance_minor=shift.variance_minor,
        **totals,
    )


@router.post("/shifts/{shift_id}/cash", response_model=CashMoveRead, status_code=201)
@transactional
def move_cash(
    shift_id: int,
    payload: CashMoveRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(cashier_access),
) -> CashMoveRead:
    service = PosService(session)
    principal.check_location(service.shift(shift_id).location_id)
    amount = payload.amount_minor if payload.direction == "in" else -payload.amount_minor
    movement = service.move_cash(
        shift_id,
        amount,
        payload.reason,
        payload.client_reference,
        principal.email,
        principal.role,
    )
    return CashMoveRead.model_validate(movement)


@router.post("/sales", response_model=SaleRead, status_code=201)
@transactional
def create_sale(
    payload: SaleCreateRequest,
    response: Response,
    session: Session = Depends(get_session),
    principal: Principal = Depends(cashier_access),
) -> SaleRead:
    service = PosService(session)
    location_id = service.shift(payload.shift_id).location_id
    principal.check_location(location_id)
    lines = [line.model_dump() for line in payload.lines]
    payments = [payment.model_dump() for payment in payload.payments]
    buyer = payload.buyer.model_dump(exclude_none=True) if payload.buyer else None
    existing = service.retried_sale(
        location_id, payload.client_reference, lines, payments, principal.email, buyer
    )
    if existing is not None:
        response.status_code = 200
        return _sale_read(service, existing)
    sale = service.create_sale(
        payload.shift_id,
        lines,
        payments,
        principal.email,
        payload.client_reference,
        buyer,
    )
    return _sale_read(service, sale)


@router.post("/sales/{sale_id}/void", response_model=SaleRead)
@transactional
def void_sale(
    sale_id: int,
    payload: SaleVoidRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(manager_access),
) -> SaleRead:
    service = PosService(session)
    return _sale_read(service, service.void_sale(
        sale_id, payload.reason, principal.email, payload.refund_card_minor
    ))


@router.get("/sales", response_model=list[SaleRead])
def list_sales(
    filters: Annotated[SaleFilters, Query()],
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> list[SaleRead]:
    if filters.location_id is not None:
        principal.check_location(filters.location_id)
    service = PosService(session)
    rows = service.sales(filters, principal.location_ids)
    return [_sale_read(service, sale) for sale in rows]


@router.post("/sales/{sale_id}/returns", response_model=ReturnRead, status_code=201)
@transactional
def return_goods(
    sale_id: int,
    payload: ReturnRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(manager_access),
) -> ReturnRead:
    saved = ReturnService(session).create(
        sale_id,
        payload.shift_id,
        [line.model_dump() for line in payload.lines],
        payload.reason,
        payload.client_reference,
        principal.email,
        payload.refund_card_minor,
    )
    return ReturnRead.model_validate(saved)


@router.get("/sales/{sale_id}/returns", response_model=list[ReturnRead])
def list_returns(
    sale_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> list[ReturnRead]:
    principal.check_location(PosService(session).sale(sale_id).location_id)
    return [ReturnRead.model_validate(row) for row in ReturnService(session).returns(sale_id)]


@router.get("/sales/{sale_id}/receipt", response_class=PlainTextResponse)
def print_receipt(
    sale_id: int,
    reprint: bool = False,
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> str:
    principal.check_location(PosService(session).sale(sale_id).location_id)
    return printed_receipt(session, sale_id, reprint=reprint)


@router.get("/sales/{sale_id}", response_model=SaleRead)
def get_sale(
    sale_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> SaleRead:
    service = PosService(session)
    sale = service.sale(sale_id)
    principal.check_location(sale.location_id)
    return _sale_read(service, sale)

