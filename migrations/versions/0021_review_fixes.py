"""login attempts, shift cash, refunds, retry references, e-receipt fields

Revision ID: 0021_review_fixes
Revises: 0020_user_locations
Create Date: 2026-12-14
"""
import sqlalchemy as sa
from alembic import op

revision = "0021_review_fixes"
down_revision = "0020_user_locations"
branch_labels = None
depends_on = None

ADDRESS = (("governate", 100), ("region_city", 100), ("street", 200), ("building_number", 100))
REASONS = "'receipt', 'issue', 'transfer_in', 'transfer_out', 'adjustment', 'sale_void'"
INDEXES = (
    ("ix_pos_shifts_location", "pos_shifts", ["location_id", "id"]),
    ("ix_purchase_orders_location", "purchase_orders", ["location_id", "id"]),
    ("ix_transfers_from_location", "transfers", ["from_location_id", "id"]),
    ("ix_transfers_to_location", "transfers", ["to_location_id", "id"]),
)


def _set_reasons(reasons: str) -> None:
    with op.batch_alter_table("stock_movements") as batch:
        batch.drop_constraint("ck_stock_movements_reason", type_="check")
        batch.create_check_constraint("ck_stock_movements_reason", f"reason in ({reasons})")


def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column(
            "id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), primary_key=True
        ),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("ip", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_login_attempts_ip", "login_attempts", ["ip", "created_at"])

    with op.batch_alter_table("locations") as batch:
        for name, length in ADDRESS:
            batch.add_column(sa.Column(name, sa.String(length=length), nullable=True))
    with op.batch_alter_table("pos_shifts") as batch:
        batch.add_column(sa.Column("expected_cash_minor", sa.Integer(), nullable=True))

    with op.batch_alter_table("pos_sales") as batch:
        batch.add_column(sa.Column("refund_cash_minor", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("refund_card_minor", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE pos_sales SET "
        "refund_cash_minor = CASE WHEN refund_method = 'cash' THEN refund_minor ELSE 0 END, "
        "refund_card_minor = CASE WHEN refund_method = 'card' THEN refund_minor ELSE 0 END "
        "WHERE refund_method IS NOT NULL"
    )
    with op.batch_alter_table("pos_sales") as batch:
        batch.drop_column("refund_minor")
        batch.drop_column("refund_method")

    with op.batch_alter_table("stock_movements") as batch:
        batch.add_column(sa.Column("client_reference", sa.String(length=64), nullable=True))
    _set_reasons(f"{REASONS}, 'sale'")
    op.create_index(
        "uq_stock_movements_client_reference",
        "stock_movements",
        ["location_id", "product_id", "client_reference"],
        unique=True,
        postgresql_where=sa.text("client_reference is not null"),
        sqlite_where=sa.text("client_reference is not null"),
    )
    with op.batch_alter_table("goods_receipts") as batch:
        batch.add_column(sa.Column("client_reference", sa.String(length=64), nullable=True))
        batch.create_unique_constraint(
            "uq_goods_receipts_client_reference", ["order_id", "client_reference"]
        )

    with op.batch_alter_table("fiscal_documents") as batch:
        batch.add_column(
            sa.Column("kind", sa.String(length=8), nullable=False, server_default="sale")
        )
        batch.drop_constraint("uq_fiscal_documents_sale", type_="unique")
        batch.create_unique_constraint("uq_fiscal_documents_sale_kind", ["sale_id", "kind"])
        batch.create_check_constraint("ck_fiscal_documents_kind", "kind in ('sale', 'return')")
    with op.batch_alter_table("fiscal_documents") as batch:
        batch.alter_column("kind", server_default=None)
    # older documents have the wrong UUID and cannot be sent, each device starts a new chain
    op.execute("UPDATE fiscal_documents SET state = 'expired' WHERE state = 'pending'")
    op.execute("UPDATE pos_devices SET last_uuid = NULL")

    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade() -> None:
    for name, table, _ in INDEXES:
        op.drop_index(name, table_name=table)

    op.execute("DELETE FROM fiscal_documents WHERE kind = 'return'")
    with op.batch_alter_table("fiscal_documents") as batch:
        batch.drop_constraint("ck_fiscal_documents_kind", type_="check")
        batch.drop_constraint("uq_fiscal_documents_sale_kind", type_="unique")
        batch.create_unique_constraint("uq_fiscal_documents_sale", ["sale_id"])
        batch.drop_column("kind")

    with op.batch_alter_table("goods_receipts") as batch:
        batch.drop_constraint("uq_goods_receipts_client_reference", type_="unique")
        batch.drop_column("client_reference")
    op.drop_index("uq_stock_movements_client_reference", table_name="stock_movements")
    op.execute("UPDATE stock_movements SET reason = 'issue' WHERE reason = 'sale'")
    _set_reasons(REASONS)
    with op.batch_alter_table("stock_movements") as batch:
        batch.drop_column("client_reference")

    with op.batch_alter_table("pos_sales") as batch:
        batch.add_column(sa.Column("refund_method", sa.String(length=16), nullable=True))
        batch.add_column(sa.Column("refund_minor", sa.Integer(), nullable=True))
    # a split refund does not fit the old columns, the cash part is kept
    op.execute(
        "UPDATE pos_sales SET "
        "refund_method = CASE WHEN refund_cash_minor > 0 THEN 'cash' ELSE 'card' END, "
        "refund_minor = CASE WHEN refund_cash_minor > 0 THEN refund_cash_minor "
        "ELSE refund_card_minor END "
        "WHERE refund_cash_minor IS NOT NULL"
    )
    with op.batch_alter_table("pos_sales") as batch:
        batch.drop_column("refund_card_minor")
        batch.drop_column("refund_cash_minor")
    with op.batch_alter_table("pos_shifts") as batch:
        batch.drop_column("expected_cash_minor")
    with op.batch_alter_table("locations") as batch:
        for name, _ in ADDRESS:
            batch.drop_column(name)
    op.drop_index("ix_login_attempts_ip", table_name="login_attempts")
    op.drop_table("login_attempts")
