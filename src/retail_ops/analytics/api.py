from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.db import get_session
from ..core.security import Principal, require_roles
from .service import AnalyticsService

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])

read_access = require_roles("admin", "operator", "viewer")


@router.get("/dataset")
def analytics_dataset(
    start: date = Query(alias="from", ge=date(2000, 1, 1), le=date(2100, 1, 1)),
    end: date = Query(alias="to", ge=date(2000, 1, 1), le=date(2100, 1, 1)),
    location_id: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> dict:
    """Sales, money in and out, products, hours and baskets for a period and the one before it."""
    if location_id is not None:
        principal.check_location(location_id)
    if end < start:
        start, end = end, start
    if (end - start).days > 366:
        start = end - timedelta(days=366)
    service = AnalyticsService(session)
    return service.dataset(start, end, service.branches(location_id, principal.location_ids))
