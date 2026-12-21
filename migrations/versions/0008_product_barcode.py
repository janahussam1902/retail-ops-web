"""product barcode

Revision ID: 0008_product_barcode
Revises: 0006_document_counters
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0008_product_barcode"
down_revision = "0007_document_counters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("barcode", sa.String(length=64), nullable=True))
        batch.create_unique_constraint("uq_products_barcode", ["barcode"])
        batch.create_check_constraint(
            "ck_products_barcode_length", "barcode is null or length(barcode) between 4 and 64"
        )


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_constraint("ck_products_barcode_length", type_="check")
        batch.drop_constraint("uq_products_barcode", type_="unique")
        batch.drop_column("barcode")
