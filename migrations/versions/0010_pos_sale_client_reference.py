"""sale client reference

Revision ID: 0007_pos_sale_client_reference
Revises: 0006_product_price_changes
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0010_pos_sale_client_reference"
down_revision = "0009_product_price_changes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("pos_sales") as batch:
        batch.add_column(sa.Column("client_reference", sa.String(length=64), nullable=True))
        batch.create_unique_constraint(
            "uq_pos_sales_client_reference", ["location_id", "client_reference"]
        )


def downgrade() -> None:
    with op.batch_alter_table("pos_sales") as batch:
        batch.drop_constraint("uq_pos_sales_client_reference", type_="unique")
        batch.drop_column("client_reference")
