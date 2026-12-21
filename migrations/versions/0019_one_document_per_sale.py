"""one fiscal document per sale

Revision ID: 0019_one_document_per_sale
Revises: 0018_line_tax_snapshot
Create Date: 2026-12-11
"""
from alembic import op

revision = "0019_one_document_per_sale"
down_revision = "0018_line_tax_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("fiscal_documents") as batch:
        batch.create_unique_constraint("uq_fiscal_documents_sale", ["sale_id"])


def downgrade() -> None:
    with op.batch_alter_table("fiscal_documents") as batch:
        batch.drop_constraint("uq_fiscal_documents_sale", type_="unique")
