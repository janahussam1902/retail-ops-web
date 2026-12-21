"""sale void

Revision ID: 0009_sale_void
Revises: 0008_document_sequences
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0011_sale_void"
down_revision = "0010_pos_sale_client_reference"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pos_sales") as batch:
        batch.add_column(sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("voided_by", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("void_reason", sa.String(length=255), nullable=True))
        batch.create_check_constraint(
            "ck_pos_sales_void_complete",
            "voided_at is null or (voided_by is not null and void_reason is not null)",
        )

    with op.batch_alter_table("stock_movements") as batch:
        batch.drop_constraint("ck_stock_movements_reason", type_="check")
        batch.create_check_constraint(
            "ck_stock_movements_reason",
            "reason in ('receipt', 'issue', 'transfer_in', 'transfer_out', 'adjustment', "
            "'sale_void')",
        )


def downgrade() -> None:
    op.execute("UPDATE stock_movements SET reason = 'adjustment' WHERE reason = 'sale_void'")
    with op.batch_alter_table("stock_movements") as batch:
        batch.drop_constraint("ck_stock_movements_reason", type_="check")
        batch.create_check_constraint(
            "ck_stock_movements_reason",
            "reason in ('receipt', 'issue', 'transfer_in', 'transfer_out', 'adjustment')",
        )

    op.execute("UPDATE pos_sales SET voided_at = null, voided_by = null, void_reason = null")
    with op.batch_alter_table("pos_sales") as batch:
        batch.drop_constraint("ck_pos_sales_void_complete", type_="check")
        batch.drop_column("void_reason")
        batch.drop_column("voided_by")
        batch.drop_column("voided_at")
