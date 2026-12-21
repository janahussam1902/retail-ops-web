"""pos tables

Revision ID: 0002_pos
Revises: 0001_inventory_core
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_pos"
down_revision = "0001_inventory_core"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(
            sa.Column("price_minor", sa.Integer(), nullable=False, server_default="0")
        )
        batch.create_check_constraint("ck_products_price_non_negative", "price_minor >= 0")

    op.create_table(
        "pos_shifts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("cashier_email", sa.String(length=320), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False, server_default="open"),
        sa.Column("opening_float_minor", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("closing_count_minor", sa.Integer(), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status in ('open', 'closed')", name="ck_pos_shifts_status"),
        sa.CheckConstraint("opening_float_minor >= 0", name="ck_pos_shifts_opening_float"),
        sa.CheckConstraint(
            "closing_count_minor is null or closing_count_minor >= 0",
            name="ck_pos_shifts_closing_count",
        ),
        sa.CheckConstraint("status = 'open' or closed_at is not null", name="ck_pos_shifts_closed_at"),
    )
    op.create_index("ix_pos_shifts_location_status", "pos_shifts", ["location_id", "status"])

    op.create_table(
        "pos_sales",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(length=32), nullable=False),
        sa.UniqueConstraint("reference", name="uq_pos_sales_reference"),
        sa.Column("shift_id", sa.Integer(), sa.ForeignKey("pos_shifts.id"), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("cashier_email", sa.String(length=320), nullable=False),
        sa.Column("total_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="EGP"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("total_minor > 0", name="ck_pos_sales_total_positive"),
        sa.CheckConstraint("currency = 'EGP'", name="ck_pos_sales_currency"),
    )
    op.create_index("ix_pos_sales_shift", "pos_sales", ["shift_id"])

    op.create_table(
        "pos_sale_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("pos_sales.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price_minor", sa.Integer(), nullable=False),
        sa.Column("line_total_minor", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_pos_sale_lines_quantity_positive"),
        sa.CheckConstraint("unit_price_minor > 0", name="ck_pos_sale_lines_price_positive"),
        sa.CheckConstraint("line_total_minor > 0", name="ck_pos_sale_lines_total_positive"),
    )
    op.create_index("ix_pos_sale_lines_sale", "pos_sale_lines", ["sale_id"])

    op.create_table(
        "pos_payments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sale_id", sa.Integer(), sa.ForeignKey("pos_sales.id"), nullable=False),
        sa.Column("method", sa.String(length=8), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("method in ('cash', 'card')", name="ck_pos_payments_method"),
        sa.CheckConstraint("amount_minor > 0", name="ck_pos_payments_amount_positive"),
    )
    op.create_index("ix_pos_payments_sale", "pos_payments", ["sale_id"])


def downgrade() -> None:
    op.drop_index("ix_pos_payments_sale", table_name="pos_payments")
    op.drop_table("pos_payments")
    op.drop_index("ix_pos_sale_lines_sale", table_name="pos_sale_lines")
    op.drop_table("pos_sale_lines")
    op.drop_index("ix_pos_sales_shift", table_name="pos_sales")
    op.drop_table("pos_sales")
    op.drop_index("ix_pos_shifts_location_status", table_name="pos_shifts")
    op.drop_table("pos_shifts")
    with op.batch_alter_table("products") as batch:
        batch.drop_constraint("ck_products_price_non_negative", type_="check")
        batch.drop_column("price_minor")

