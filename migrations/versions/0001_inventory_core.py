"""inventory tables

Revision ID: 0001_inventory_core
Revises:
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0001_inventory_core"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=320), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="viewer"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role in ('admin', 'operator', 'viewer')", name="ck_users_role"),
        sa.CheckConstraint("length(email) between 3 and 320", name="ck_users_email_length"),
    )

    op.create_table(
        "products",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("sku", sa.String(length=64), nullable=False, unique=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("unit", sa.String(length=16), nullable=False, server_default="unit"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(sku) between 1 and 64", name="ck_products_sku_length"),
        sa.CheckConstraint("length(name) between 1 and 200", name="ck_products_name_length"),
    )

    op.create_table(
        "locations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False, unique=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("kind in ('warehouse', 'branch')", name="ck_locations_kind"),
        sa.CheckConstraint("length(code) between 1 and 32", name="ck_locations_code_length"),
    )

    op.create_table(
        "stock_levels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("location_id", "product_id", name="uq_stock_levels_location_product"),
        sa.CheckConstraint("quantity >= 0", name="ck_stock_levels_quantity_non_negative"),
    )
    op.create_index("ix_stock_levels_product", "stock_levels", ["product_id"])

    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("quantity_delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("reference", sa.String(length=64), nullable=True),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.String(length=320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("quantity_delta <> 0", name="ck_stock_movements_delta_non_zero"),
        sa.CheckConstraint(
            "reason in ('receipt', 'issue', 'transfer_in', 'transfer_out', 'adjustment')",
            name="ck_stock_movements_reason",
        ),
    )
    op.create_index("ix_stock_movements_location_product", "stock_movements", ["location_id", "product_id"])
    op.create_index("ix_stock_movements_created_at", "stock_movements", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_stock_movements_created_at", table_name="stock_movements")
    op.drop_index("ix_stock_movements_location_product", table_name="stock_movements")
    op.drop_table("stock_movements")
    op.drop_index("ix_stock_levels_product", table_name="stock_levels")
    op.drop_table("stock_levels")
    op.drop_table("locations")
    op.drop_table("products")
    op.drop_table("users")

