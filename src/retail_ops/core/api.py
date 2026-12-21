import json
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_session
from .models import AuditEntry
from .security import require_roles

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])


class AuditFilters(BaseModel):
    user_email: str | None = Field(default=None, max_length=320)
    action: str | None = Field(default=None, max_length=64)
    before_id: int | None = Field(default=None, gt=0)
    limit: int = Field(default=50, ge=1, le=500)


class AuditRead(BaseModel):
    id: int
    user_email: str
    action: str
    details: dict
    created_at: datetime


@router.get(
    "", response_model=list[AuditRead], dependencies=[Depends(require_roles("admin"))]
)
def list_audit(
    filters: Annotated[AuditFilters, Query()],
    session: Session = Depends(get_session),
) -> list[AuditRead]:
    stmt = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(filters.limit)
    if filters.user_email is not None:
        stmt = stmt.where(AuditEntry.user_email == filters.user_email.strip().lower())
    if filters.action is not None:
        stmt = stmt.where(AuditEntry.action == filters.action)
    if filters.before_id is not None:
        stmt = stmt.where(AuditEntry.id < filters.before_id)
    return [
        AuditRead(
            id=row.id,
            user_email=row.user_email,
            action=row.action,
            details=json.loads(row.details),
            created_at=row.created_at,
        )
        for row in session.scalars(stmt)
    ]
