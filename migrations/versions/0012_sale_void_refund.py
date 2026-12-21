"""void refund

Revision ID: 0010_sale_void_refund
Revises: 0009_sale_void
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0012_sale_void_refund"
down_revision = "0011_sale_void"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pos_sales") as batch:
        batch.add_column(sa.Column("refund_method", sa.String(length=16), nullable=True))
        batch.add_column(sa.Column("refund_minor", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("pos_sales") as batch:
        batch.drop_column("refund_minor")
        batch.drop_column("refund_method")
