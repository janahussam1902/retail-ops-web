"""returns, cash movements, audit log, token version, receipt submission

Revision ID: 0022_returns_users_audit
Revises: 0021_review_fixes
Create Date: 2026-12-14
"""
import sqlalchemy as sa
from alembic import op

revision = "0022_returns_users_audit"
down_revision = "0021_review_fixes"
branch_labels = None
depends_on = None

BIG = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
REASONS = (
    "'receipt', 'issue', 'transfer_in', 'transfer_out', 'adjustment', 'sale', 'sale_void'"
)
ORDER_STATUSES = "'open', 'partially_received', 'received', 'cancelled'"


def _check(table: str, name: str, condition: str) -> None:
    with op.batch_alter_table(table) as batch:
        batch.drop_constraint(name, type_="check")
        batch.create_check_constraint(name, condition)


def _created() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("id", BIG, primary_key=True),
        sa.Column("user_email", sa.String(length=320), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        _created(),
    )
    op.create_index("ix_audit_log_user", "audit_log", ["user_email", "id"])
    op.create_index("ix_audit_log_action", "audit_log", ["action", "id"])

    op.add_column(
        "users", sa.Column("token_version", sa.Integer(), nullable=False, server_default="0")
    )
    with op.batch_alter_table("users") as batch:
        batch.alter_column("token_version", server_default=None)

    with op.batch_alter_table("pos_shifts") as batch:
        batch.add_column(sa.Column("device_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "pos_shifts_device_id_fkey", "pos_devices", ["device_id"], ["id"]
        )
    op.create_index("ix_pos_devices_location", "pos_devices", ["location_id"])
    op.create_index("ix_pos_sales_location", "pos_sales", ["location_id", "id"])
    op.add_column(
        "pos_payments", sa.Column("terminal_reference", sa.String(length=64), nullable=True)
    )
    op.create_index(
        "ix_pos_payments_terminal_reference", "pos_payments", ["terminal_reference"]
    )

    op.create_table(
        "pos_cash_movements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shift_id", sa.Integer(), sa.ForeignKey("pos_shifts.id"), nullable=False),
        sa.Column("client_reference", sa.String(length=64), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("created_by", sa.String(length=320), nullable=False),
        _created(),
        sa.UniqueConstraint(
            "shift_id", "client_reference", name="uq_pos_cash_movements_client_reference"
        ),
        sa.CheckConstraint("amount_minor <> 0", name="ck_pos_cash_movements_amount"),
    )

    op.create_table(
        "pos_returns",
        sa.Column("id", BIG, primary_key=True),
        sa.Column("reference", sa.String(length=64), nullable=False),
        sa.Column("client_reference", sa.String(length=64), nullable=False),
        sa.Column("sale_id", BIG, sa.ForeignKey("pos_sales.id"), nullable=False),
        sa.Column("shift_id", sa.Integer(), sa.ForeignKey("pos_shifts.id"), nullable=False),
        sa.Column("location_id", sa.Integer(), sa.ForeignKey("locations.id"), nullable=False),
        sa.Column("total_minor", sa.Integer(), nullable=False),
        sa.Column("refund_cash_minor", sa.Integer(), nullable=False),
        sa.Column("refund_card_minor", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("created_by", sa.String(length=320), nullable=False),
        _created(),
        sa.UniqueConstraint("reference", name="uq_pos_returns_reference"),
        sa.UniqueConstraint(
            "location_id", "client_reference", name="uq_pos_returns_client_reference"
        ),
        sa.CheckConstraint(
            "refund_cash_minor >= 0 and refund_card_minor >= 0 "
            "and refund_cash_minor + refund_card_minor = total_minor",
            name="ck_pos_returns_refund",
        ),
        sa.CheckConstraint("total_minor > 0", name="ck_pos_returns_total_positive"),
    )
    op.create_index("ix_pos_returns_sale", "pos_returns", ["sale_id"])
    op.create_index("ix_pos_returns_shift", "pos_returns", ["shift_id"])
    op.create_index(
        "ix_pos_returns_location_created", "pos_returns", ["location_id", "created_at"]
    )
    op.create_table(
        "pos_return_lines",
        sa.Column("id", BIG, primary_key=True),
        sa.Column("return_id", BIG, sa.ForeignKey("pos_returns.id"), nullable=False),
        sa.Column("sale_line_id", BIG, sa.ForeignKey("pos_sale_lines.id"), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("line_total_minor", sa.Integer(), nullable=False),
        sa.Column("net_minor", sa.Integer(), nullable=True),
        sa.Column("tax_minor", sa.Integer(), nullable=True),
        sa.CheckConstraint("quantity > 0", name="ck_pos_return_lines_quantity_positive"),
    )
    op.create_index("ix_pos_return_lines_return", "pos_return_lines", ["return_id"])
    _check("stock_movements", "ck_stock_movements_reason", f"reason in ({REASONS}, 'sale_return')")

    with op.batch_alter_table("fiscal_documents") as batch:
        batch.add_column(sa.Column("return_id", BIG, nullable=True))
        batch.add_column(sa.Column("submission_uuid", sa.String(length=64), nullable=True))
        batch.create_foreign_key(
            "fiscal_documents_return_id_fkey", "pos_returns", ["return_id"], ["id"]
        )
        batch.drop_constraint("uq_fiscal_documents_sale_kind", type_="unique")
        batch.create_unique_constraint("uq_fiscal_documents_return", ["return_id"])
    op.create_index(
        "uq_fiscal_documents_sale_kind",
        "fiscal_documents",
        ["sale_id", "kind"],
        unique=True,
        postgresql_where=sa.text("return_id is null"),
        sqlite_where=sa.text("return_id is null"),
    )
    op.create_index("ix_fiscal_documents_sale", "fiscal_documents", ["sale_id"])

    with op.batch_alter_table("purchase_orders") as batch:
        batch.add_column(sa.Column("closed_by", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("close_reason", sa.String(length=255), nullable=True))
    _check("purchase_orders", "ck_purchase_orders_status", f"status in ({ORDER_STATUSES}, 'closed')")


def downgrade() -> None:
    returns = op.get_bind().scalar(sa.text("select count(*) from pos_returns"))
    cash = op.get_bind().scalar(sa.text("select count(*) from pos_cash_movements"))
    if returns or cash:
        raise RuntimeError("returns or cash movements exist and the older version cannot hold them")

    op.execute("UPDATE purchase_orders SET status = 'partially_received' WHERE status = 'closed'")
    _check("purchase_orders", "ck_purchase_orders_status", f"status in ({ORDER_STATUSES})")
    with op.batch_alter_table("purchase_orders") as batch:
        batch.drop_column("close_reason")
        batch.drop_column("closed_by")

    op.drop_index("ix_fiscal_documents_sale", table_name="fiscal_documents")
    op.drop_index("uq_fiscal_documents_sale_kind", table_name="fiscal_documents")
    with op.batch_alter_table("fiscal_documents") as batch:
        batch.drop_constraint("uq_fiscal_documents_return", type_="unique")
        batch.drop_constraint("fiscal_documents_return_id_fkey", type_="foreignkey")
        batch.create_unique_constraint("uq_fiscal_documents_sale_kind", ["sale_id", "kind"])
        batch.drop_column("submission_uuid")
        batch.drop_column("return_id")

    _check("stock_movements", "ck_stock_movements_reason", f"reason in ({REASONS})")
    op.drop_table("pos_return_lines")
    op.drop_table("pos_returns")
    op.drop_table("pos_cash_movements")
    op.drop_index("ix_pos_payments_terminal_reference", table_name="pos_payments")
    with op.batch_alter_table("pos_payments") as batch:
        batch.drop_column("terminal_reference")
    op.drop_index("ix_pos_sales_location", table_name="pos_sales")
    op.drop_index("ix_pos_devices_location", table_name="pos_devices")
    with op.batch_alter_table("pos_shifts") as batch:
        batch.drop_constraint("pos_shifts_device_id_fkey", type_="foreignkey")
        batch.drop_column("device_id")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("token_version")
    op.drop_table("audit_log")
