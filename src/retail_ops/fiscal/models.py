from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..core.db import Base


class PosDevice(Base):
    __tablename__ = "pos_devices"
    __table_args__ = (
        UniqueConstraint("serial_number", name="uq_pos_devices_serial"),
        CheckConstraint("status in ('active', 'retired')", name="ck_pos_devices_status"),
        Index("ix_pos_devices_location", "location_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    location_id: Mapped[int] = mapped_column(ForeignKey("locations.id"), nullable=False)
    serial_number: Mapped[str] = mapped_column(String(100), nullable=False)
    model_framework: Mapped[str] = mapped_column(String(10), nullable=False, default="")
    os_version: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    next_sequence: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    last_uuid: Mapped[str | None] = mapped_column(String(64))
    last_issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FiscalDocument(Base):
    __tablename__ = "fiscal_documents"
    __table_args__ = (
        UniqueConstraint("uuid", name="uq_fiscal_documents_uuid"),
        Index(
            "uq_fiscal_documents_sale_kind",
            "sale_id",
            "kind",
            unique=True,
            postgresql_where=text("return_id is null"),
            sqlite_where=text("return_id is null"),
        ),
        UniqueConstraint("return_id", name="uq_fiscal_documents_return"),
        CheckConstraint("kind in ('sale', 'return')", name="ck_fiscal_documents_kind"),
        UniqueConstraint("device_id", "sequence_no", name="uq_fiscal_documents_device_sequence"),
        CheckConstraint(
            "state in ('pending', 'submitted', 'accepted', 'rejected', 'expired')",
            name="ck_fiscal_documents_state",
        ),
        Index("ix_fiscal_documents_pending", "state", "created_at"),
        Index("ix_fiscal_documents_sale", "sale_id"),
    )

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True
    )
    sale_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("pos_sales.id"),
        nullable=False,
    )
    # empty on the return receipt of a void
    return_id: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), ForeignKey("pos_returns.id")
    )
    kind: Mapped[str] = mapped_column(String(8), nullable=False, default="sale")
    device_id: Mapped[int] = mapped_column(ForeignKey("pos_devices.id"), nullable=False)
    sequence_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    uuid: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_uuid: Mapped[str | None] = mapped_column(String(64))
    payload: Mapped[str] = mapped_column(String, nullable=False, default="")
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submission_uuid: Mapped[str | None] = mapped_column(String(64))


class ProductFiscalProfile(Base):
    __tablename__ = "product_fiscal_profiles"
    __table_args__ = (
        UniqueConstraint("product_id", "effective_from", name="uq_fiscal_profiles_product_effective"),
        CheckConstraint(
            "tax_treatment in ('standard', 'reduced', 'exempt', 'zero_export', "
            "'table_percentage', 'table_fixed', 'out_of_scope')",
            name="ck_fiscal_profiles_treatment",
        ),
        CheckConstraint("rate_bp is null or rate_bp >= 0", name="ck_fiscal_profiles_rate"),
        Index("ix_fiscal_profiles_product", "product_id", "effective_from"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    tax_treatment: Mapped[str] = mapped_column(String(16), nullable=False)
    tax_type: Mapped[str | None] = mapped_column(String(4))
    tax_subtype: Mapped[str | None] = mapped_column(String(8))
    rate_bp: Mapped[int | None] = mapped_column(Integer)
    fixed_tax_minor: Mapped[int | None] = mapped_column(Integer)
    price_includes_tax: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    item_type: Mapped[str] = mapped_column(String(4), nullable=False, default="EGS")
    item_code: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    unit_type: Mapped[str] = mapped_column(String(30), nullable=False, default="EA")
    unit_quantity_milli: Mapped[int] = mapped_column(Integer, nullable=False, default=1000)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
