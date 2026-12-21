"""user locations

Revision ID: 0020_user_locations
Revises: 0019_one_document_per_sale
Create Date: 2026-12-14
"""
import sqlalchemy as sa
from alembic import op

revision = "0020_user_locations"
down_revision = "0019_one_document_per_sale"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_locations",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), primary_key=True),
    )
    with op.batch_alter_table("pos_sales") as batch:
        batch.alter_column(
            "reference",
            existing_type=sa.String(length=32),
            type_=sa.String(length=64),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("pos_sales") as batch:
        batch.alter_column(
            "reference",
            existing_type=sa.String(length=64),
            type_=sa.String(length=32),
            existing_nullable=False,
        )
    op.drop_table("user_locations")
