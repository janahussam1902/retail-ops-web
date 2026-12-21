from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import Principal, require_roles
from .schemas import (
    MovementRead,
    MovementResult,
    ReconciliationRead,
    StockAdjustRequest,
    StockLevelRead,
    StockMoveRequest,
)
from .service import InventoryService

router = APIRouter(prefix="/api/v1/stock", tags=["inventory"])

read_access = require_roles("admin", "operator", "viewer")
move_access = require_roles("admin", "operator")
correct_access = require_roles("admin")


def _stock_read(row) -> StockLevelRead:
    return StockLevelRead(
        location_id=row.location_id,
        location_code=row.location.code,
        product_id=row.product_id,
        sku=row.product.sku,
        quantity=row.quantity,
        updated_at=row.updated_at,
    )


@router.post("/receipts", response_model=MovementResult, status_code=201)
@transactional
def receive_stock(
    payload: StockMoveRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(move_access),
) -> MovementResult:
    principal.check_location(payload.location_id)
    movement, stock = InventoryService(session).receive(
        payload.location_id, payload.product_id, payload.quantity, payload.reference,
        payload.note, principal.email, payload.client_reference,
    )
    return MovementResult(movement=MovementRead.model_validate(movement), stock=_stock_read(stock))


@router.post("/issues", response_model=MovementResult, status_code=201)
@transactional
def issue_stock(
    payload: StockMoveRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(move_access),
) -> MovementResult:
    principal.check_location(payload.location_id)
    movement, stock = InventoryService(session).issue(
        payload.location_id, payload.product_id, payload.quantity, payload.reference,
        payload.note, principal.email, payload.client_reference,
    )
    return MovementResult(movement=MovementRead.model_validate(movement), stock=_stock_read(stock))


@router.post("/adjustments", response_model=MovementResult, status_code=201)
@transactional
def adjust_stock(
    payload: StockAdjustRequest,
    session: Session = Depends(get_session),
    principal: Principal = Depends(correct_access),
) -> MovementResult:
    movement, stock = InventoryService(session).adjust(
        payload.location_id, payload.product_id, payload.quantity_delta, payload.note,
        principal.email, payload.reference, payload.client_reference,
    )
    return MovementResult(movement=MovementRead.model_validate(movement), stock=_stock_read(stock))


@router.get("", response_model=list[StockLevelRead])
def list_stock(
    location_id: int | None = Query(default=None, gt=0),
    product_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=500, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=10_000_000),
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> list[StockLevelRead]:
    if location_id is not None:
        principal.check_location(location_id)
    rows = InventoryService(session).stock(
        location_id, product_id, limit, offset, principal.location_ids
    )
    return [_stock_read(row) for row in rows]


@router.get("/reconciliation", response_model=ReconciliationRead)
def reconcile_stock(
    location_id: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_session),
    _: Principal = Depends(correct_access),
) -> ReconciliationRead:
    return ReconciliationRead.model_validate(
        InventoryService(session).reconciliation(location_id)
    )


@router.get("/movements", response_model=list[MovementRead])
def list_movements(
    location_id: int | None = Query(default=None, gt=0),
    product_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=500),
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> list[MovementRead]:
    if location_id is not None:
        principal.check_location(location_id)
    rows = InventoryService(session).movements(
        location_id, product_id, limit, principal.location_ids
    )
    return [MovementRead.model_validate(row) for row in rows]

