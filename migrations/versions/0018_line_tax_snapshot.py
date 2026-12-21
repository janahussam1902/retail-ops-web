"""tax columns on sale lines

Revision ID: 0018_line_tax_snapshot
Revises: 0017_fiscal_shadow
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0018_line_tax_snapshot"
down_revision = "0017_fiscal_shadow"
branch_labels = None
depends_on = None

COLUMNS = [
    ("net_minor", sa.Integer()),
    ("tax_minor", sa.Integer()),
    ("tax_type", sa.String(length=4)),
    ("tax_subtype", sa.String(length=8)),
    ("rate_bp", sa.Integer()),
    ("item_code", sa.String(length=100)),
    ("item_type", sa.String(length=4)),
    ("unit_type", sa.String(length=30)),
    ("description", sa.String(length=500)),
]


def upgrade() -> None:
    with op.batch_alter_table("pos_sale_lines") as batch:
        for name, type_ in COLUMNS:
            batch.add_column(sa.Column(name, type_, nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("pos_sale_lines") as batch:
        for name, _ in reversed(COLUMNS):
            batch.drop_column(name)
