"""shift override

Revision ID: 0013_shift_override
Revises: 0012_sale_void_refund
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0013_shift_override"
down_revision = "0012_sale_void_refund"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pos_shifts") as batch:
        batch.add_column(sa.Column("closed_by", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("override_by", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("override_reason", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("override_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("pos_shifts") as batch:
        batch.drop_column("override_at")
        batch.drop_column("override_reason")
        batch.drop_column("override_by")
        batch.drop_column("closed_by")
