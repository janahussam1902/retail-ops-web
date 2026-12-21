"""product price history

Revision ID: 0006_product_price_changes
Revises: 0005_product_barcodes
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0009_product_price_changes"
down_revision = "0008_product_barcode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_price_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("old_price_minor", sa.Integer(), nullable=False),
        sa.Column("new_price_minor", sa.Integer(), nullable=False),
        sa.Column("changed_by", sa.String(length=320), nullable=False),
        sa.Column(
            "changed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("old_price_minor >= 0", name="ck_price_changes_old_non_negative"),
        sa.CheckConstraint("new_price_minor >= 0", name="ck_price_changes_new_non_negative"),
    )
    op.create_index("ix_price_changes_product", "product_price_changes", ["product_id"])


def downgrade() -> None:
    op.drop_index("ix_price_changes_product", table_name="product_price_changes")
    op.drop_table("product_price_changes")
