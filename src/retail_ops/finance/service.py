from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalog.service import CatalogService
from ..core.errors import NotFoundError, ValidationError
from .models import Expense


class ExpenseService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create(
        self,
        location_id: int,
        category: str,
        amount_minor: int,
        note: str | None,
        actor: str,
        spent_at: datetime | None = None,
    ) -> Expense:
        CatalogService(self.session).require_location(location_id)
        category = category.strip()
        if not category:
            raise ValidationError("an expense needs a category")
        expense = Expense(
            location_id=location_id,
            category=category,
            amount_minor=amount_minor,
            note=(note or "").strip() or None,
            created_by=actor,
        )
        if spent_at is not None:
            expense.spent_at = spent_at
        self.session.add(expense)
        self.session.flush()
        return expense

    def between(
        self, starts: datetime, ends: datetime, locations: frozenset[int] | None
    ) -> list[Expense]:
        query = select(Expense).where(Expense.spent_at >= starts, Expense.spent_at < ends)
        if locations is not None:
            query = query.where(Expense.location_id.in_(locations))
        return list(self.session.scalars(query.order_by(Expense.spent_at.desc())))

    def remove(self, expense_id: int, locations: frozenset[int] | None) -> None:
        expense = self.session.get(Expense, expense_id)
        if expense is None or (locations is not None and expense.location_id not in locations):
            raise NotFoundError(f"expense {expense_id} does not exist")
        self.session.delete(expense)
        self.session.flush()
