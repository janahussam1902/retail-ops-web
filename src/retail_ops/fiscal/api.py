from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import require_roles
from .schemas import (
    DeviceCreate,
    DeviceRead,
    DeviceUpdate,
    DocumentRead,
    ProfileRead,
    ProfileRequest,
)
from .service import FiscalService

router = APIRouter(
    prefix="/api/v1/fiscal", tags=["fiscal"], dependencies=[Depends(require_roles("admin"))]
)


@router.post("/devices", response_model=DeviceRead, status_code=201)
@transactional
def create_device(payload: DeviceCreate, session: Session = Depends(get_session)) -> DeviceRead:
    return DeviceRead.model_validate(FiscalService(session).add_device(payload.model_dump()))


@router.get("/devices", response_model=list[DeviceRead])
def list_devices(
    location_id: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_session),
) -> list[DeviceRead]:
    return [DeviceRead.model_validate(row) for row in FiscalService(session).devices(location_id)]


@router.patch("/devices/{device_id}", response_model=DeviceRead)
@transactional
def set_device_status(
    device_id: int, payload: DeviceUpdate, session: Session = Depends(get_session)
) -> DeviceRead:
    device = FiscalService(session).set_device_status(device_id, payload.status)
    return DeviceRead.model_validate(device)


@router.get("/products/{product_id}/profiles", response_model=list[ProfileRead])
def list_profiles(product_id: int, session: Session = Depends(get_session)) -> list[ProfileRead]:
    return [ProfileRead.model_validate(row) for row in FiscalService(session).profiles(product_id)]


@router.put("/products/{product_id}/profile", response_model=ProfileRead)
@transactional
def set_profile(
    product_id: int, payload: ProfileRequest, session: Session = Depends(get_session)
) -> ProfileRead:
    profile = FiscalService(session).set_profile(product_id, payload.model_dump())
    return ProfileRead.model_validate(profile)


@router.get("/documents", response_model=list[DocumentRead])
def list_documents(
    state: Literal["pending", "submitted", "accepted", "rejected", "expired"] | None = None,
    sale_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[DocumentRead]:
    rows = FiscalService(session).documents(state, sale_id, limit)
    return [DocumentRead.model_validate(row) for row in rows]
