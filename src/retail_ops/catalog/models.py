from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("length(sku) between 1 and 64", name="ck_products_sku_length"),
        CheckConstraint("length(name) between 1 and 200", name="ck_products_name_length"),
        CheckConstraint("price_minor >= 0", name="ck_products_price_non_negative"),
        CheckConstraint("cost_minor >= 0", name="ck_products_cost_non_negative"),
        CheckConstraint(
            "barcode is null or length(barcode) between 4 and 64", name="ck_products_barcode_length"
        ),
        UniqueConstraint("barcode", name="uq_products_barcode"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    unit: Mapped[str] = mapped_column(String(16), nullable=False, default="unit")
    barcode: Mapped[str | None] = mapped_column(String(64))
    price_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # what one unit costs to buy; purchase receipts are the better source when present
    cost_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    category: Mapped[str] = mapped_column(String(100), nullable=False, default="", server_default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ProductPriceChange(Base):
    __tablename__ = "product_price_changes"
    __table_args__ = (
        CheckConstraint("old_price_minor >= 0", name="ck_price_changes_old_non_negative"),
        CheckConstraint("new_price_minor >= 0", name="ck_price_changes_new_non_negative"),
        Index("ix_price_changes_product", "product_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    old_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    new_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    changed_by: Mapped[str] = mapped_column(String(320), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Location(Base):
    __tablename__ = "locations"
    __table_args__ = (
        CheckConstraint("kind in ('warehouse', 'branch')", name="ck_locations_kind"),
        CheckConstraint("length(code) between 1 and 32", name="ck_locations_code_length"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    governate: Mapped[str | None] = mapped_column(String(100))
    region_city: Mapped[str | None] = mapped_column(String(100))
    street: Mapped[str | None] = mapped_column(String(200))
    building_number: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

