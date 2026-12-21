"""bigint sale foreign keys

Revision ID: 0016_sale_fk_and_names
Revises: 0015_ledger_access_paths
Create Date: 2026-12-11
"""
import sqlalchemy as sa
from alembic import op

revision = "0016_sale_fk_and_names"
down_revision = "0015_ledger_access_paths"
branch_labels = None
depends_on = None

RENAMES = [
    ("pos_sales", "reference", "uq_pos_sales_reference"),
    ("purchase_orders", "reference", "uq_purchase_orders_reference"),
    ("goods_receipts", "reference", "uq_goods_receipts_reference"),
    ("transfers", "reference", "uq_transfers_reference"),
]


def _is_postgres() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    if not _is_postgres():
        return
    for table in ("pos_payments", "pos_sale_lines"):
        op.alter_column(table, "sale_id", type_=sa.BigInteger(), existing_nullable=False)
    for table, column, name in RENAMES:
        op.execute(
            f"""
            DO $$
            DECLARE old_name text;
            BEGIN
                SELECT con.conname INTO old_name
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                WHERE rel.relname = '{table}'
                  AND con.contype = 'u'
                  AND pg_get_constraintdef(con.oid) = 'UNIQUE ({column})';
                IF old_name IS NOT NULL AND old_name <> '{name}' THEN
                    EXECUTE format('ALTER TABLE %I RENAME CONSTRAINT %I TO %I',
                                   '{table}', old_name, '{name}');
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    if not _is_postgres():
        return
    for table in ("pos_payments", "pos_sale_lines"):
        op.alter_column(table, "sale_id", type_=sa.Integer(), existing_nullable=False)
