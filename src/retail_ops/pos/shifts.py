from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..catalog.service import CatalogService
from ..core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError
from ..fiscal.models import PosDevice
from .models import CashMovement, Sale, SaleReturn, Shift
from .shift_schemas import ShiftFilters


def utcnow() -> datetime:
    return datetime.now(UTC)


class ShiftService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.catalog = CatalogService(session)

    @staticmethod
    def change_minor(sale: Sale) -> int:
        return sum(p.amount_minor for p in sale.payments) - sale.total_minor

    def open_shift(
        self,
        location_id: int,
        cashier_email: str,
        opening_float_minor: int,
        device_id: int | None = None,
    ) -> Shift:
        location = self.catalog.require_location(location_id)
        if location.kind != "branch":
            raise ValidationError(f"location {location.code} is not a branch")
        if device_id is not None:
            device = self.session.get(PosDevice, device_id)
            if device is None or device.location_id != location_id or device.status != "active":
                raise ValidationError(f"device {device_id} is not active in {location.code}")
        existing = self.session.scalar(
            select(Shift).where(
                Shift.location_id == location_id,
                Shift.cashier_email == cashier_email,
                Shift.status == "open",
            )
        )
        if existing is not None:
            raise ConflictError(f"shift {existing.id} is already open for {cashier_email}")
        shift = Shift(
            location_id=location_id,
            cashier_email=cashier_email,
            opening_float_minor=opening_float_minor,
            device_id=device_id,
        )
        self.session.add(shift)
        try:
            self.session.flush()
        except IntegrityError as exc:
            self.session.rollback()
            raise ConflictError(f"shift is already open for {cashier_email}") from exc
        return shift

    def current_shift(self, location_id: int, cashier_email: str) -> Shift | None:
        return self.session.scalar(
            select(Shift).where(
                Shift.location_id == location_id,
                Shift.cashier_email == cashier_email,
                Shift.status == "open",
            )
        )

    def lock_shift(self, shift_id: int) -> Shift:
        # locked so the shift cannot close during a sale, a void or a return
        shift = self.session.get(Shift, shift_id, with_for_update=True, populate_existing=True)
        if shift is None:
            raise NotFoundError(f"shift {shift_id} does not exist")
        return shift

    @staticmethod
    def check_open(shift: Shift) -> None:
        if shift.status != "open":
            raise ConflictError(f"shift {shift.id} is closed")

    def lock_open_shift(self, shift_id: int) -> Shift:
        shift = self.lock_shift(shift_id)
        self.check_open(shift)
        return shift

    def shift(self, shift_id: int) -> Shift:
        shift = self.session.get(Shift, shift_id)
        if shift is None:
            raise NotFoundError(f"shift {shift_id} does not exist")
        return shift

    def shifts(self, filters: ShiftFilters) -> list[Shift]:
        stmt = select(Shift).order_by(Shift.id.desc()).limit(filters.limit)
        if filters.location_id is not None:
            stmt = stmt.where(Shift.location_id == filters.location_id)
        if filters.status is not None:
            stmt = stmt.where(Shift.status == filters.status)
        if filters.since is not None:
            stmt = stmt.where(Shift.opened_at >= filters.since.astimezone(UTC))
        return list(self.session.scalars(stmt))

    def close_shift(
        self,
        shift_id: int,
        closing_count_minor: int,
        actor: str,
        actor_role: str,
        reason: str | None = None,
    ) -> tuple[Shift, dict[str, int]]:
        shift = self.lock_open_shift(shift_id)
        if shift.cashier_email != actor and actor_role != "admin":
            raise ForbiddenError("this shift belongs to another cashier")
        if shift.cashier_email != actor:
            if not reason or not reason.strip():
                raise ValidationError("closing another cashier's drawer needs a reason")
            shift.override_by = actor
            shift.override_reason = reason.strip()
            shift.override_at = utcnow()
        sales = self.session.scalars(select(Sale).where(Sale.shift_id == shift.id)).all()
        cash_sales = cash_voided = change_given = cash_refunded = 0
        for sale in sales:
            change = self.change_minor(sale)
            cash = sum(p.amount_minor for p in sale.payments if p.method == "cash") - change
            change_given += change
            cash_sales += cash
            if sale.voided_at is not None:
                cash_voided += cash
                cash_refunded += sale.refund_cash_minor or 0
        cash_returned = self._sum(SaleReturn.refund_cash_minor, SaleReturn.shift_id == shift.id)
        cash_in = self._sum(
            CashMovement.amount_minor,
            CashMovement.shift_id == shift.id,
            CashMovement.amount_minor > 0,
        )
        cash_out = -self._sum(
            CashMovement.amount_minor,
            CashMovement.shift_id == shift.id,
            CashMovement.amount_minor < 0,
        )
        shift.status = "closed"
        shift.closing_count_minor = closing_count_minor
        shift.expected_cash_minor = (
            shift.opening_float_minor
            + cash_sales
            - cash_refunded
            - cash_returned
            + cash_in
            - cash_out
        )
        shift.closed_at = utcnow()
        shift.closed_by = actor
        self.session.flush()
        return shift, {
            "cash_sales_minor": cash_sales,
            "change_given_minor": change_given,
            "cash_voided_minor": cash_voided,
            "refunds_minor": cash_refunded,
            "cash_returned_minor": cash_returned,
            "cash_in_minor": cash_in,
            "cash_out_minor": cash_out,
        }

    def _sum(self, column, *conditions) -> int:
        return int(self.session.scalar(select(func.sum(column)).where(*conditions)) or 0)

    def move_cash(
        self,
        shift_id: int,
        amount_minor: int,
        reason: str,
        client_reference: str,
        actor: str,
        actor_role: str,
    ) -> CashMovement:
        shift = self.lock_shift(shift_id)
        if shift.cashier_email != actor and actor_role != "admin":
            raise ForbiddenError("this shift belongs to another cashier")
        existing = self.session.scalar(
            select(CashMovement).where(
                CashMovement.shift_id == shift_id,
                CashMovement.client_reference == client_reference,
            )
        )
        if existing is not None:
            if (existing.amount_minor, existing.reason) != (amount_minor, reason):
                raise ConflictError(
                    f"client reference {client_reference} was used for another cash movement"
                )
            return existing
        self.check_open(shift)
        movement = CashMovement(
            shift_id=shift_id,
            amount_minor=amount_minor,
            reason=reason,
            client_reference=client_reference,
            created_by=actor,
        )
        self.session.add(movement)
        self.session.flush()
        return movement
