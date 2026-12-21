from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..catalog.models import Location, Product
from ..core.db import Base

MOVEMENT_REASONS = (
    "receipt",
    "issue",
    "transfer_in",
    "transfer_out",
    "adjustment",
    "sale",
    "sale_void",
    "sale_return",
)


def utcnow() -> datetime:
    return datetime.now(UTC)


class StockLevel(Base):
    __tablename__ = "stock_levels"
    __table_args__ = (
        UniqueConstraint("location_id", "product_id", name="uq_stock_levels_location_product"),
        CheckConstraint("quantity >= 0", name="ck_stock_levels_quantity_non_negative"),
        Index("ix_stock_levels_product", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    location: Mapped[Location] = relationship(lazy="joined")
    product: Mapped[Product] = relationship(lazy="joined")


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("quantity_delta <> 0", name="ck_stock_movements_delta_non_zero"),
        CheckConstraint(
            "reason in ('receipt', 'issue', 'transfer_in', 'transfer_out', 'adjustment', "
            "'sale', 'sale_void', 'sale_return')",
            name="ck_stock_movements_reason",
        ),
        Index("ix_stock_movements_location_product", "location_id", "product_id", "id"),
        Index("ix_stock_movements_product_id", "product_id", "id"),
        Index("ix_stock_movements_location_id", "location_id", "id"),
        Index("ix_stock_movements_reference", "reference"),
        Index(
            "uq_stock_movements_client_reference",
            "location_id",
            "product_id",
            "client_reference",
            unique=True,
            postgresql_where=text("client_reference is not null"),
            sqlite_where=text("client_reference is not null"),
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(String(255))
    client_reference: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

