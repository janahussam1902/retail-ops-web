"""product cost and category, expenses, imported sales

Revision ID: 0023_analytics_expenses_imports
Revises: 0022_returns_users_audit
Create Date: 2026-12-20
"""
import sqlalchemy as sa
from alembic import op

revision = "0023_analytics_expenses_imports"
down_revision = "0022_returns_users_audit"
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("cost_minor", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("category", sa.String(length=100), nullable=False, server_default=""))
        batch.create_check_constraint("ck_products_cost_non_negative", "cost_minor >= 0")

    op.create_table(
        "expenses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=255)),
        sa.Column("spent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_expenses_amount_positive"),
        sa.CheckConstraint("length(category) between 1 and 100", name="ck_expenses_category_length"),
    )
    op.create_index("ix_expenses_location_spent", "expenses", ["location_id", "spent_at"])

    op.create_table(
        "imported_sales",
        sa.Column("id", BIG, primary_key=True),
        sa.Column("batch", sa.String(length=64), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("sold_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(length=64)),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("total_minor", sa.Integer(), nullable=False),
        sa.Column("payment", sa.String(length=8), nullable=False),
        sa.Column("created_by", sa.String(length=320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_imported_sales_quantity_positive"),
        sa.CheckConstraint("total_minor >= 0", name="ck_imported_sales_total_non_negative"),
        sa.CheckConstraint("payment in ('cash', 'card')", name="ck_imported_sales_payment"),
    )
    op.create_index("ix_imported_sales_location_sold", "imported_sales", ["location_id", "sold_at"])
    op.create_index("ix_imported_sales_batch", "imported_sales", ["batch"])


def downgrade() -> None:
    op.drop_index("ix_imported_sales_batch", table_name="imported_sales")
    op.drop_index("ix_imported_sales_location_sold", table_name="imported_sales")
    op.drop_table("imported_sales")
    op.drop_index("ix_expenses_location_spent", table_name="expenses")
    op.drop_table("expenses")
    with op.batch_alter_table("products") as batch:
        batch.drop_constraint("ck_products_cost_non_negative", type_="check")
        batch.drop_column("category")
        batch.drop_column("cost_minor")
