"""fiscal tables

Revision ID: 0017_fiscal_shadow
Revises: 0016_sale_fk_and_names
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0017_fiscal_shadow"
down_revision = "0016_sale_fk_and_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pos_devices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("serial_number", sa.String(length=100), nullable=False),
        sa.Column("model_framework", sa.String(length=10), nullable=False),
        sa.Column("os_version", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("next_sequence", sa.BigInteger(), nullable=False),
        sa.Column("last_uuid", sa.String(length=64), nullable=True),
        sa.Column("last_issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("serial_number", name="uq_pos_devices_serial"),
        sa.CheckConstraint("status in ('active', 'retired')", name="ck_pos_devices_status"),
    )

    op.create_table(
        "fiscal_documents",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("sale_id", sa.BigInteger(), sa.ForeignKey("pos_sales.id"), nullable=False),
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("pos_devices.id"), nullable=False),
        sa.Column("sequence_no", sa.BigInteger(), nullable=False),
        sa.Column("uuid", sa.String(length=64), nullable=False),
        sa.Column("previous_uuid", sa.String(length=64), nullable=True),
        sa.Column("payload", sa.String(), nullable=False),
        sa.Column("state", sa.String(length=16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("uuid", name="uq_fiscal_documents_uuid"),
        sa.UniqueConstraint(
            "device_id", "sequence_no", name="uq_fiscal_documents_device_sequence"
        ),
        sa.CheckConstraint(
            "state in ('pending', 'submitted', 'accepted', 'rejected', 'expired')",
            name="ck_fiscal_documents_state",
        ),
    )
    op.create_index(
        "ix_fiscal_documents_pending", "fiscal_documents", ["state", "created_at"]
    )

    op.create_table(
        "product_fiscal_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("tax_treatment", sa.String(length=16), nullable=False),
        sa.Column("tax_type", sa.String(length=4), nullable=True),
        sa.Column("tax_subtype", sa.String(length=8), nullable=True),
        sa.Column("rate_bp", sa.Integer(), nullable=True),
        sa.Column("fixed_tax_minor", sa.Integer(), nullable=True),
        sa.Column("price_includes_tax", sa.Boolean(), nullable=False),
        sa.Column("item_type", sa.String(length=4), nullable=False),
        sa.Column("item_code", sa.String(length=100), nullable=False),
        sa.Column("unit_type", sa.String(length=30), nullable=False),
        sa.Column("unit_quantity_milli", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.UniqueConstraint(
            "product_id", "effective_from", name="uq_fiscal_profiles_product_effective"
        ),
        sa.CheckConstraint(
            "tax_treatment in ('standard', 'reduced', 'exempt', 'zero_export', "
            "'table_percentage', 'table_fixed', 'out_of_scope')",
            name="ck_fiscal_profiles_treatment",
        ),
        sa.CheckConstraint("rate_bp is null or rate_bp >= 0", name="ck_fiscal_profiles_rate"),
    )
    op.create_index(
        "ix_fiscal_profiles_product", "product_fiscal_profiles", ["product_id", "effective_from"]
    )


def downgrade() -> None:
    op.drop_index("ix_fiscal_profiles_product", table_name="product_fiscal_profiles")
    op.drop_table("product_fiscal_profiles")
    op.drop_index("ix_fiscal_documents_pending", table_name="fiscal_documents")
    op.drop_table("fiscal_documents")
    op.drop_table("pos_devices")
