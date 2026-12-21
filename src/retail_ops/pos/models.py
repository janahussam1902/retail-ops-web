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

from ..catalog.models import Product
from ..core.db import Base

PAYMENT_METHODS = ("cash", "card")


def utcnow() -> datetime:
    return datetime.now(UTC)


class Shift(Base):
    __tablename__ = "pos_shifts"
    __table_args__ = (
        Index(
            "uq_pos_shifts_open_per_cashier",
            "location_id",
            "cashier_email",
            unique=True,
            postgresql_where=text("status = 'open'"),
            sqlite_where=text("status = 'open'"),
        ),
        CheckConstraint("status in ('open', 'closed')", name="ck_pos_shifts_status"),
        CheckConstraint("opening_float_minor >= 0", name="ck_pos_shifts_opening_float"),
        CheckConstraint(
            "closing_count_minor is null or closing_count_minor >= 0",
            name="ck_pos_shifts_closing_count",
        ),
        CheckConstraint(
            "status = 'open' or closed_at is not null", name="ck_pos_shifts_closed_at"
        ),
        Index("ix_pos_shifts_location", "location_id", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("pos_devices.id"))
    cashier_email: Mapped[str] = mapped_column(String(320), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")
    opening_float_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    closing_count_minor: Mapped[int | None] = mapped_column(Integer)
    expected_cash_minor: Mapped[int | None] = mapped_column(Integer)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[str | None] = mapped_column(String(320))
    override_by: Mapped[str | None] = mapped_column(String(320))
    override_reason: Mapped[str | None] = mapped_column(String(255))
    override_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def variance_minor(self) -> int | None:
        if self.closing_count_minor is None or self.expected_cash_minor is None:
            return None
        return self.closing_count_minor - self.expected_cash_minor


class Sale(Base):
    __tablename__ = "pos_sales"
    __table_args__ = (
        UniqueConstraint("reference", name="uq_pos_sales_reference"),
        UniqueConstraint(
            "location_id", "client_reference", name="uq_pos_sales_client_reference"
        ),
        CheckConstraint("total_minor > 0", name="ck_pos_sales_total_positive"),
        CheckConstraint("currency = 'EGP'", name="ck_pos_sales_currency"),
        Index("ix_pos_sales_shift", "shift_id"),
        Index("ix_pos_sales_location", "location_id", "id"),
        Index("ix_pos_sales_location_created", "location_id", "created_at"),
        CheckConstraint(
            "voided_at is null or (voided_by is not null and void_reason is not null)",
            name="ck_pos_sales_void_complete",
        ),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    reference: Mapped[str] = mapped_column(String(64), nullable=False)
    client_reference: Mapped[str | None] = mapped_column(String(64))
    shift_id: Mapped[int] = mapped_column(ForeignKey("pos_shifts.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    cashier_email: Mapped[str] = mapped_column(String(320), nullable=False)
    total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EGP")
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_by: Mapped[str | None] = mapped_column(String(320))
    void_reason: Mapped[str | None] = mapped_column(String(255))
    refund_cash_minor: Mapped[int | None] = mapped_column(Integer)
    refund_card_minor: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    lines: Mapped[list["SaleLine"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan", lazy="selectin"
    )
    payments: Mapped[list["Payment"]] = relationship(
        back_populates="sale", cascade="all, delete-orphan", lazy="selectin"
    )


class SaleLine(Base):
    __tablename__ = "pos_sale_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pos_sale_lines_quantity_positive"),
        CheckConstraint("unit_price_minor > 0", name="ck_pos_sale_lines_price_positive"),
        CheckConstraint("line_total_minor > 0", name="ck_pos_sale_lines_total_positive"),
        Index("ix_pos_sale_lines_sale", "sale_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    sale_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("pos_sales.id"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    net_minor: Mapped[int | None] = mapped_column(Integer)
    tax_minor: Mapped[int | None] = mapped_column(Integer)
    tax_type: Mapped[str | None] = mapped_column(String(4))
    tax_subtype: Mapped[str | None] = mapped_column(String(8))
    rate_bp: Mapped[int | None] = mapped_column(Integer)
    item_code: Mapped[str | None] = mapped_column(String(100))
    item_type: Mapped[str | None] = mapped_column(String(4))
    unit_type: Mapped[str | None] = mapped_column(String(30))
    description: Mapped[str | None] = mapped_column(String(500))
    unit_price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_minor: Mapped[int] = mapped_column(Integer, nullable=False)

    sale: Mapped[Sale] = relationship(back_populates="lines")
    product: Mapped[Product] = relationship(lazy="joined")


class Payment(Base):
    __tablename__ = "pos_payments"
    __table_args__ = (
        CheckConstraint("method in ('cash', 'card')", name="ck_pos_payments_method"),
        CheckConstraint("amount_minor > 0", name="ck_pos_payments_amount_positive"),
        Index("ix_pos_payments_terminal_reference", "terminal_reference"),
        Index("ix_pos_payments_sale", "sale_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    sale_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("pos_sales.id"),
        nullable=False,
    )
    method: Mapped[str] = mapped_column(String(8), nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    terminal_reference: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    sale: Mapped[Sale] = relationship(back_populates="payments")



class CashMovement(Base):
    """Cash put in the drawer or taken out of it, other than sales."""

    __tablename__ = "pos_cash_movements"
    __table_args__ = (
        UniqueConstraint(
            "shift_id", "client_reference", name="uq_pos_cash_movements_client_reference"
        ),
        CheckConstraint("amount_minor <> 0", name="ck_pos_cash_movements_amount"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shift_id: Mapped[int] = mapped_column(ForeignKey("pos_shifts.id"), nullable=False)
    client_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    # negative when cash is taken out
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class SaleReturn(Base):
    __tablename__ = "pos_returns"
    __table_args__ = (
        UniqueConstraint("reference", name="uq_pos_returns_reference"),
        UniqueConstraint(
            "location_id", "client_reference", name="uq_pos_returns_client_reference"
        ),
        CheckConstraint(
            "refund_cash_minor >= 0 and refund_card_minor >= 0 "
            "and refund_cash_minor + refund_card_minor = total_minor",
            name="ck_pos_returns_refund",
        ),
        CheckConstraint("total_minor > 0", name="ck_pos_returns_total_positive"),
        Index("ix_pos_returns_sale", "sale_id"),
        Index("ix_pos_returns_shift", "shift_id"),
        Index("ix_pos_returns_location_created", "location_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    reference: Mapped[str] = mapped_column(String(64), nullable=False)
    client_reference: Mapped[str] = mapped_column(String(64), nullable=False)
    sale_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("pos_sales.id"),
        nullable=False,
    )
    # the drawer that pays the cash back
    shift_id: Mapped[int] = mapped_column(ForeignKey("pos_shifts.id"), nullable=False)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    refund_cash_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    refund_card_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    created_by: Mapped[str] = mapped_column(String(320), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    lines: Mapped[list["SaleReturnLine"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class SaleReturnLine(Base):
    __tablename__ = "pos_return_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_pos_return_lines_quantity_positive"),
        Index("ix_pos_return_lines_return", "return_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    return_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("pos_returns.id"),
        nullable=False,
    )
    sale_line_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("pos_sale_lines.id"),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    net_minor: Mapped[int | None] = mapped_column(Integer)
    tax_minor: Mapped[int | None] = mapped_column(Integer)
