from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..core.db import get_session
from ..core.security import Principal, require_roles
from .schemas import DailySalesRead
from .service import SalesReportService

router = APIRouter(prefix="/api/v1/reports", tags=["reporting"])

read_access = require_roles("admin", "operator", "viewer")


@router.get("/sales/daily", response_model=DailySalesRead)
def daily_sales(
    day: date | None = Query(
        default=None, alias="date", ge=date(2000, 1, 1), le=date(2100, 1, 1)
    ),
    location_id: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> DailySalesRead:
    if location_id is not None:
        principal.check_location(location_id)
    return DailySalesRead.model_validate(
        SalesReportService(session).daily(day, location_id, principal.location_ids)
    )
