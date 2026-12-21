from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..catalog.models import Location
from ..core.config import get_settings
from ..pos.models import Payment, Sale, SaleReturn

NO_RETURNS = {
    "returns_count": 0,
    "returned_minor": 0,
    "returned_cash_minor": 0,
    "returned_card_minor": 0,
}


class SalesReportService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def business_day(self, day: date | None) -> tuple[date, datetime, datetime, str]:
        name = get_settings().business_timezone
        zone = ZoneInfo(name)
        local_day = day or datetime.now(zone).date()
        starts = datetime.combine(local_day, time.min, tzinfo=zone)
        ends = starts + timedelta(days=1)
        return (
            local_day,
            starts.astimezone(UTC),
            ends.astimezone(UTC),
            name,
        )

    def daily(
        self,
        day: date | None,
        location_id: int | None,
        allowed: frozenset[int] | None = None,
    ) -> dict:
        local_day, starts, ends, zone_name = self.business_day(day)
        branches = select(Location).where(Location.kind == "branch", Location.is_active.is_(True))
        if location_id is not None:
            branches = branches.where(Location.id == location_id)
        if allowed is not None:
            branches = branches.where(Location.id.in_(allowed))
        locations = self.session.scalars(branches.order_by(Location.code)).all()
        day_sales = (
            Sale.location_id.in_([location.id for location in locations]),
            Sale.created_at >= starts,
            Sale.created_at < ends,
        )
        window = (*day_sales, Sale.voided_at.is_(None))

        totals = {
            row.location_id: {"sales_count": int(row.sales_count), "gross_minor": int(row.gross)}
            for row in self.session.execute(
                select(
                    Sale.location_id,
                    func.count(Sale.id).label("sales_count"),
                    func.coalesce(func.sum(Sale.total_minor), 0).label("gross"),
                )
                .where(*window)
                .group_by(Sale.location_id)
            )
        }
        voided = {
            row.location_id: int(row.voided_count)
            for row in self.session.execute(
                select(Sale.location_id, func.count(Sale.id).label("voided_count"))
                .where(*day_sales, Sale.voided_at.is_not(None))
                .group_by(Sale.location_id)
            )
        }
        card = {
            row.location_id: int(row.amount)
            for row in self.session.execute(
                select(Sale.location_id, func.sum(Payment.amount_minor).label("amount"))
                .join(Payment, Payment.sale_id == Sale.id)
                .where(
                    *day_sales,
                    Payment.method == "card",
                    # older voids did not save the refund, it went back the way it was paid
                    or_(Sale.voided_at.is_(None), Sale.refund_card_minor.is_not(None)),
                )
                .group_by(Sale.location_id)
            )
        }
        refunded = self.session.execute(
            select(Sale.location_id, func.sum(Sale.refund_card_minor))
            .where(*day_sales, Sale.refund_card_minor.is_not(None))
            .group_by(Sale.location_id)
        )
        for branch, amount in refunded:
            card[branch] = card.get(branch, 0) - int(amount)

        # counted on the day the goods came back
        returns = {
            row.location_id: {name: int(getattr(row, name)) for name in NO_RETURNS}
            for row in self.session.execute(
                select(
                    SaleReturn.location_id,
                    func.count(SaleReturn.id).label("returns_count"),
                    func.sum(SaleReturn.total_minor).label("returned_minor"),
                    func.sum(SaleReturn.refund_cash_minor).label("returned_cash_minor"),
                    func.sum(SaleReturn.refund_card_minor).label("returned_card_minor"),
                )
                .where(
                    SaleReturn.location_id.in_([location.id for location in locations]),
                    SaleReturn.created_at >= starts,
                    SaleReturn.created_at < ends,
                )
                .group_by(SaleReturn.location_id)
            )
        }

        rows = []
        for location in locations:
            counted = totals.get(location.id, {"sales_count": 0, "gross_minor": 0})
            rows.append(
                {
                    "location_id": location.id,
                    "location_code": location.code,
                    "location_name": location.name,
                    "sales_count": counted["sales_count"],
                    "gross_minor": counted["gross_minor"],
                    # change is excluded
                    "cash_minor": counted["gross_minor"] - card.get(location.id, 0),
                    "card_minor": card.get(location.id, 0),
                    "voided_count": voided.get(location.id, 0),
                    **returns.get(location.id, NO_RETURNS),
                }
            )

        return {
            "date": local_day,
            "timezone": zone_name,
            "starts_at": starts,
            "ends_at": ends,
            "sales_count": sum(row["sales_count"] for row in rows),
            "gross_minor": sum(row["gross_minor"] for row in rows),
            "cash_minor": sum(row["cash_minor"] for row in rows),
            "card_minor": sum(row["card_minor"] for row in rows),
            "voided_count": sum(row["voided_count"] for row in rows),
            **{name: sum(row[name] for row in rows) for name in NO_RETURNS},
            "locations": rows,
        }
