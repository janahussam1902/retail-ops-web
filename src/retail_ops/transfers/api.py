from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import Principal, require_roles
from .schemas import TransferCreate, TransferLineRead, TransferRead
from .service import TransferService

router = APIRouter(prefix="/api/v1/transfers", tags=["transfers"])

read_access = require_roles("admin", "operator", "viewer")
move_access = require_roles("admin", "operator")


def _read(transfer) -> TransferRead:
    return TransferRead(
        id=transfer.id,
        reference=transfer.reference,
        from_location_code=transfer.source.code,
        to_location_code=transfer.destination.code,
        status=transfer.status,
        created_by=transfer.created_by,
        created_at=transfer.created_at,
        dispatched_at=transfer.dispatched_at,
        received_at=transfer.received_at,
        lines=[TransferLineRead(product_id=line.product_id, quantity=line.quantity) for line in transfer.lines],
    )


@router.post("", response_model=TransferRead, status_code=201)
@transactional
def create_transfer(
    payload: TransferCreate,
    session: Session = Depends(get_session),
    principal: Principal = Depends(move_access),
) -> TransferRead:
    principal.check_location(payload.from_location_id, payload.to_location_id)
    transfer = TransferService(session).create(
        payload.from_location_id,
        payload.to_location_id,
        [line.model_dump() for line in payload.lines],
        principal.email,
    )
    return _read(transfer)


@router.get("", response_model=list[TransferRead])
def list_transfers(
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> list[TransferRead]:
    rows = TransferService(session).list(status, limit, principal.location_ids)
    return [_read(row) for row in rows]


@router.get("/{transfer_id}", response_model=TransferRead)
def get_transfer(
    transfer_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> TransferRead:
    transfer = TransferService(session).transfer(transfer_id)
    principal.check_location(transfer.from_location_id, transfer.to_location_id)
    return _read(transfer)


@router.post("/{transfer_id}/dispatch", response_model=TransferRead)
@transactional
def dispatch_transfer(
    transfer_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(move_access),
) -> TransferRead:
    service = TransferService(session)
    principal.check_location(service.transfer(transfer_id).from_location_id)
    return _read(service.dispatch(transfer_id, principal.email))


@router.post("/{transfer_id}/receive", response_model=TransferRead)
@transactional
def receive_transfer(
    transfer_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(move_access),
) -> TransferRead:
    service = TransferService(session)
    principal.check_location(service.transfer(transfer_id).to_location_id)
    return _read(service.receive(transfer_id, principal.email))


@router.post("/{transfer_id}/cancel", response_model=TransferRead)
@transactional
def cancel_transfer(
    transfer_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(move_access),
) -> TransferRead:
    service = TransferService(session)
    principal.check_location(service.transfer(transfer_id).from_location_id)
    return _read(service.cancel(transfer_id))

