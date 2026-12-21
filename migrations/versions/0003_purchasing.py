"""purchasing tables

Revision ID: 0003_purchasing
Revises: 0002_pos
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_purchasing"
down_revision = "0002_pos"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False, unique=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(code) between 1 and 32", name="ck_suppliers_code_length"),
        sa.CheckConstraint("length(name) between 1 and 200", name="ck_suppliers_name_length"),
    )

    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(length=32), nullable=False),
        sa.UniqueConstraint("reference", name="uq_purchase_orders_reference"),
        sa.Column("supplier_id", sa.Integer(), sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("created_by", sa.String(length=320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "status in ('open', 'partially_received', 'received', 'cancelled')",
            name="ck_purchase_orders_status",
        ),
    )
    op.create_index("ix_purchase_orders_status", "purchase_orders", ["status"])

    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("purchase_orders.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("quantity_ordered", sa.Integer(), nullable=False),
        sa.Column("quantity_received", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unit_cost_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("quantity_ordered > 0", name="ck_po_lines_quantity_positive"),
        sa.CheckConstraint("quantity_received >= 0", name="ck_po_lines_received_non_negative"),
        sa.CheckConstraint(
            "quantity_received <= quantity_ordered", name="ck_po_lines_received_within_ordered"
        ),
        sa.CheckConstraint("unit_cost_minor >= 0", name="ck_po_lines_cost_non_negative"),
    )
    op.create_index("ix_purchase_order_lines_order", "purchase_order_lines", ["order_id"])

    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(length=32), nullable=False),
        sa.UniqueConstraint("reference", name="uq_goods_receipts_reference"),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("purchase_orders.id"), nullable=False),
        sa.Column("received_by", sa.String(length=320), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "goods_receipt_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("receipt_id", sa.Integer(), sa.ForeignKey("goods_receipts.id"), nullable=False),
        sa.Column("order_line_id", sa.Integer(), sa.ForeignKey("purchase_order_lines.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_receipt_lines_quantity_positive"),
    )
    op.create_index("ix_goods_receipt_lines_receipt", "goods_receipt_lines", ["receipt_id"])


def downgrade() -> None:
    op.drop_index("ix_goods_receipt_lines_receipt", table_name="goods_receipt_lines")
    op.drop_table("goods_receipt_lines")
    op.drop_table("goods_receipts")
    op.drop_index("ix_purchase_order_lines_order", table_name="purchase_order_lines")
    op.drop_table("purchase_order_lines")
    op.drop_index("ix_purchase_orders_status", table_name="purchase_orders")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")

