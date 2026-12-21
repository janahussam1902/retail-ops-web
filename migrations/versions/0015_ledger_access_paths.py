"""ledger indexes

Revision ID: 0015_ledger_access_paths
Revises: 0014_bigint_and_storage
Create Date: 2026-12-11
"""
from alembic import op

revision = "0015_ledger_access_paths"
down_revision = "0014_bigint_and_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_stock_movements_product_id", "stock_movements", ["product_id", "id"]
    )
    op.drop_index("ix_stock_movements_location_product", table_name="stock_movements")
    op.create_index(
        "ix_stock_movements_location_product",
        "stock_movements",
        ["location_id", "product_id", "id"],
    )
    op.drop_index("ix_stock_movements_created_at", table_name="stock_movements")
    op.drop_index("ix_pos_shifts_location_status", table_name="pos_shifts")


def downgrade() -> None:
    op.create_index("ix_pos_shifts_location_status", "pos_shifts", ["location_id", "status"])
    op.create_index("ix_stock_movements_created_at", "stock_movements", ["created_at"])
    op.drop_index("ix_stock_movements_location_product", table_name="stock_movements")
    op.create_index(
        "ix_stock_movements_location_product", "stock_movements", ["location_id", "product_id"]
    )
    op.drop_index("ix_stock_movements_product_id", table_name="stock_movements")
