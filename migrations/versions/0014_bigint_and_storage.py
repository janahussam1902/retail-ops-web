"""bigint ledger keys

Revision ID: 0014_bigint_and_storage
Revises: 0013_shift_override
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0014_bigint_and_storage"
down_revision = "0013_shift_override"
branch_labels = None
depends_on = None

WIDEN = [
    ("stock_movements", "ix_stock_movements_pkey"),
    ("pos_sales", "pos_sales_pkey"),
    ("pos_sale_lines", "pos_sale_lines_pkey"),
    ("pos_payments", "pos_payments_pkey"),
]


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    # rewrites and locks these tables, slow on a large database
    if not _is_postgres():
        return
    for table, _ in WIDEN:
        op.alter_column(table, "id", type_=sa.BigInteger(), existing_nullable=False)
        op.execute(f"ALTER SEQUENCE IF EXISTS {table}_id_seq AS bigint")

    op.execute("ALTER TABLE stock_levels SET (fillfactor = 70)")
    op.execute(
        "ALTER TABLE stock_movements SET ("
        "autovacuum_vacuum_insert_threshold = 10000, "
        "autovacuum_vacuum_insert_scale_factor = 0.0, "
        "autovacuum_analyze_scale_factor = 0.02)"
    )


def downgrade() -> None:
    if not _is_postgres():
        return
    op.execute("ALTER TABLE stock_movements RESET (autovacuum_vacuum_insert_threshold, autovacuum_vacuum_insert_scale_factor, autovacuum_analyze_scale_factor)")
    op.execute("ALTER TABLE stock_levels RESET (fillfactor)")
    for table, _ in WIDEN:
        op.execute(f"ALTER SEQUENCE IF EXISTS {table}_id_seq AS integer")
        op.alter_column(table, "id", type_=sa.Integer(), existing_nullable=False)
