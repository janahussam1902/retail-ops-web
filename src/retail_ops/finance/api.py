from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from ..analytics.periods import local_bounds
from ..core.audit import transactional
from ..core.db import get_session
from ..core.security import Principal, require_roles
from .schemas import ExpenseCreate, ExpenseRead
from .service import ExpenseService

router = APIRouter(prefix="/api/v1/expenses", tags=["finance"])

read_access = require_roles("admin", "operator", "viewer")
write_access = require_roles("admin", "operator")
remove_access = require_roles("admin")


@router.post("", response_model=ExpenseRead, status_code=201)
@transactional
def create_expense(
    payload: ExpenseCreate,
    session: Session = Depends(get_session),
    principal: Principal = Depends(write_access),
) -> ExpenseRead:
    principal.check_location(payload.location_id)
    expense = ExpenseService(session).create(
        payload.location_id,
        payload.category,
        payload.amount_minor,
        payload.note,
        principal.email,
        payload.spent_at,
    )
    return ExpenseRead.model_validate(expense)


@router.get("", response_model=list[ExpenseRead])
def list_expenses(
    start: date = Query(alias="from", ge=date(2000, 1, 1), le=date(2100, 1, 1)),
    end: date = Query(alias="to", ge=date(2000, 1, 1), le=date(2100, 1, 1)),
    location_id: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_session),
    principal: Principal = Depends(read_access),
) -> list[ExpenseRead]:
    locations = principal.location_ids
    if location_id is not None:
        principal.check_location(location_id)
        locations = frozenset({location_id})
    starts, ends = local_bounds(start, end)
    rows = ExpenseService(session).between(starts, ends, locations)
    return [ExpenseRead.model_validate(row) for row in rows]


@router.delete("/{expense_id}", status_code=204)
@transactional
def delete_expense(
    expense_id: int,
    session: Session = Depends(get_session),
    principal: Principal = Depends(remove_access),
) -> Response:
    ExpenseService(session).remove(expense_id, principal.location_ids)
    return Response(status_code=204)
