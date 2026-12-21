"""transfer tables

Revision ID: 0004_transfers
Revises: 0003_purchasing
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0004_transfers"
down_revision = "0003_purchasing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "transfers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(length=32), nullable=False),
        sa.UniqueConstraint("reference", name="uq_transfers_reference"),
        sa.Column("from_location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("to_location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False, server_default="ready"),
        sa.Column("created_by", sa.String(length=320), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('ready', 'in_transit', 'done', 'cancelled')", name="ck_transfers_status"
        ),
        sa.CheckConstraint(
            "from_location_id <> to_location_id", name="ck_transfers_distinct_locations"
        ),
        sa.CheckConstraint("status <> 'done' or received_at is not null", name="ck_transfers_received_at"),
    )
    op.create_index("ix_transfers_status", "transfers", ["status"])

    op.create_table(
        "transfer_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("transfer_id", sa.Integer(), sa.ForeignKey("transfers.id"), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_transfer_lines_quantity_positive"),
    )
    op.create_index("ix_transfer_lines_transfer", "transfer_lines", ["transfer_id"])


def downgrade() -> None:
    op.drop_index("ix_transfer_lines_transfer", table_name="transfer_lines")
    op.drop_table("transfer_lines")
    op.drop_index("ix_transfers_status", table_name="transfers")
    op.drop_table("transfers")

