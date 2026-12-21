"""missing indexes

Revision ID: 0006_index_coverage
Revises: 0004_transfers
Create Date: 2026-12-11
"""
from alembic import op

revision = "0006_index_coverage"
down_revision = "0005_shift_ownership"
branch_labels = None
depends_on = None

INDEXES = (
    ("ix_stock_movements_location_id", "stock_movements", ["location_id", "id"]),
    ("ix_stock_movements_reference", "stock_movements", ["reference"]),
    ("ix_pos_sales_location_created", "pos_sales", ["location_id", "created_at"]),
)


def _create(name: str, table: str, columns: list[str]) -> None:
    if op.get_context().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.create_index(name, table, columns, postgresql_concurrently=True)
    else:
        op.create_index(name, table, columns)


def _drop(name: str, table: str) -> None:
    if op.get_context().dialect.name == "postgresql":
        with op.get_context().autocommit_block():
            op.drop_index(name, table_name=table, postgresql_concurrently=True)
    else:
        op.drop_index(name, table_name=table)


def upgrade() -> None:
    for name, table, columns in INDEXES:
        _create(name, table, columns)


def downgrade() -> None:
    for name, table, _ in reversed(INDEXES):
        _drop(name, table)
