from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import Principal, require_roles
from .schemas import (
    LocationAddress,
    LocationCreate,
    LocationRead,
    PriceChangeRead,
    ProductCreate,
    ProductRead,
    ProductUpdate,
)
from .service import CatalogService

router = APIRouter(prefix="/api/v1", tags=["catalog"])

read_access = require_roles("admin", "operator", "viewer")
write_access = require_roles("admin")


@router.post("/products", response_model=ProductRead, status_code=201)
@transactional
def create_product(
    payload: ProductCreate,
    session: Session = Depends(get_session),
    _: Principal = Depends(write_access),
) -> ProductRead:
    product = CatalogService(session).create_product(
        payload.sku,
        payload.name,
        payload.unit,
        payload.price_minor,
        payload.barcode,
        payload.cost_minor,
        payload.category,
    )
    return ProductRead.model_validate(product)


@router.get("/products/by-barcode/{barcode}", response_model=ProductRead)
def product_by_barcode(
    barcode: str,
    session: Session = Depends(get_session),
    _: Principal = Depends(read_access),
) -> ProductRead:
    return ProductRead.model_validate(CatalogService(session).product_for_sale_by_barcode(barcode))


@router.get("/products", response_model=list[ProductRead])
def list_products(
    limit: int = Query(default=500, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=10_000_000),
    session: Session = Depends(get_session),
    _: Principal = Depends(read_access),
) -> list[ProductRead]:
    rows = CatalogService(session).products(limit, offset)
    return [ProductRead.model_validate(row) for row in rows]


@router.patch("/products/{product_id}", response_model=ProductRead)
@transactional
def update_product(
    product_id: int,
    payload: ProductUpdate,
    session: Session = Depends(get_session),
    principal: Principal = Depends(write_access),
) -> ProductRead:
    product = CatalogService(session).update_product(
        product_id, payload.model_dump(exclude_unset=True), principal.email
    )
    return ProductRead.model_validate(product)


@router.get("/products/{product_id}/price-history", response_model=list[PriceChangeRead])
def product_price_history(
    product_id: int,
    session: Session = Depends(get_session),
    _: Principal = Depends(read_access),
) -> list[PriceChangeRead]:
    return [
        PriceChangeRead.model_validate(row) for row in CatalogService(session).price_changes(product_id)
    ]


@router.post("/locations", response_model=LocationRead, status_code=201)
@transactional
def create_location(
    payload: LocationCreate,
    session: Session = Depends(get_session),
    _: Principal = Depends(write_access),
) -> LocationRead:
    location = CatalogService(session).create_location(payload.code, payload.name, payload.kind)
    return LocationRead.model_validate(location)


@router.put("/locations/{location_id}/address", response_model=LocationRead)
@transactional
def set_location_address(
    location_id: int,
    payload: LocationAddress,
    session: Session = Depends(get_session),
    _: Principal = Depends(write_access),
) -> LocationRead:
    location = CatalogService(session).set_address(location_id, payload.model_dump())
    return LocationRead.model_validate(location)


@router.get("/locations", response_model=list[LocationRead])
def list_locations(
    session: Session = Depends(get_session),
    _: Principal = Depends(read_access),
) -> list[LocationRead]:
    return [LocationRead.model_validate(row) for row in CatalogService(session).locations()]

