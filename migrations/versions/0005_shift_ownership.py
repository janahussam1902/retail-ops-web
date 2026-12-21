"""one open shift per cashier

Revision ID: 0005_shift_ownership
Revises: 0004_transfers
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_shift_ownership"
down_revision = "0004_transfers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_pos_shifts_open_per_cashier",
        "pos_shifts",
        ["location_id", "cashier_email"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
        sqlite_where=sa.text("status = 'open'"),
    )


def downgrade() -> None:
    op.drop_index("uq_pos_shifts_open_per_cashier", table_name="pos_shifts")

