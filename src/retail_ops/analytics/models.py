from datetime import UTC, datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class ImportedSale(Base):
    """A sales line brought in from a spreadsheet, from before this system.

    It feeds the reports and the analysis only: it moves no stock and writes no receipt.
    """

    __tablename__ = "imported_sales"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_imported_sales_quantity_positive"),
        CheckConstraint("total_minor >= 0", name="ck_imported_sales_total_non_negative"),
        CheckConstraint("payment in ('cash', 'card')", name="ck_imported_sales_payment"),
        Index("ix_imported_sales_location_sold", "location_id", "sold_at"),
        Index("ix_imported_sales_batch", "batch"),
    )

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    batch: Mapped[str] = mapped_column(String(64), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    sold_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(64))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    payment: Mapped[str] = mapped_column(String(8), nullable=False, default="cash")
    created_by: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
