"""document counters

Revision ID: 0007_document_counters
Revises: 0005_index_coverage
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0007_document_counters"
down_revision = "0006_index_coverage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_counters",
        sa.Column("scope", sa.String(length=32), primary_key=True),
        sa.Column("kind", sa.String(length=16), primary_key=True),
        sa.Column("value", sa.Integer(), nullable=False, server_default="0"),
    )

    op.execute(
        """
        insert into document_counters (scope, kind, value)
        select l.code, 'sale',
               coalesce(max(cast(substr(s.reference, length(l.code) + 2) as integer)), 0)
        from pos_sales s
        join locations l on l.id = s.location_id
        where s.reference like l.code || '-%'
        group by l.code
        """
    )
    for kind, table, prefix_length in (
        ("purchase_order", "purchase_orders", 3),
        ("goods_receipt", "goods_receipts", 3),
        ("transfer", "transfers", 3),
    ):
        op.execute(
            f"""
            insert into document_counters (scope, kind, value)
            select '', '{kind}',
                   coalesce(max(cast(substr(reference, {prefix_length + 1}) as integer)), 0)
            from {table}
            """
        )


def downgrade() -> None:
    op.drop_table("document_counters")
