from datetime import UTC, datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..catalog.models import Location, Product
from ..core.db import Base

TRANSFER_STATUSES = ("ready", "in_transit", "done", "cancelled")


def utcnow() -> datetime:
    return datetime.now(UTC)


class Transfer(Base):
    __tablename__ = "transfers"
    __table_args__ = (
        UniqueConstraint("reference", name="uq_transfers_reference"),
        CheckConstraint(
            "status in ('ready', 'in_transit', 'done', 'cancelled')", name="ck_transfers_status"
        ),
        CheckConstraint("from_location_id <> to_location_id", name="ck_transfers_distinct_locations"),
        CheckConstraint(
            "status <> 'done' or received_at is not null", name="ck_transfers_received_at"
        ),
        Index("ix_transfers_status", "status"),
        Index("ix_transfers_from_location", "from_location_id", "id"),
        Index("ix_transfers_to_location", "to_location_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), nullable=False)
    from_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    to_location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="ready")
    created_by: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    source: Mapped[Location] = relationship(foreign_keys=[from_location_id], lazy="joined")
    destination: Mapped[Location] = relationship(foreign_keys=[to_location_id], lazy="joined")
    lines: Mapped[list["TransferLine"]] = relationship(
        back_populates="transfer", cascade="all, delete-orphan", lazy="selectin"
    )


class TransferLine(Base):
    __tablename__ = "transfer_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_transfer_lines_quantity_positive"),
        Index("ix_transfer_lines_transfer", "transfer_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transfer_id: Mapped[int] = mapped_column(ForeignKey("transfers.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    transfer: Mapped[Transfer] = relationship(back_populates="lines")
    product: Mapped[Product] = relationship(lazy="joined")

