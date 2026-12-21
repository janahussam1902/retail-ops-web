from sqlalchemy.dialects import postgresql

from conftest import requires_postgres
from retail_ops.core.db import session_scope
from retail_ops.inventory.repository import InventoryRepository
from retail_ops.inventory.service import InventoryService


def test_lock_query_has_no_join():
    with session_scope() as session:
        statement = InventoryRepository(session).lock_statement(1, [1])
        sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in sql
    assert "JOIN" not in sql
    assert "ORDER BY stock_levels.product_id" in sql


@requires_postgres
def test_receipt_and_issue_on_postgres(engine, seeded):
    with session_scope() as session:
        service = InventoryService(session)
        _, stock = service.receive(
            seeded["warehouse_id"], seeded["product_id"], 12, "PO-1", None, "tester"
        )
        assert stock.quantity == 12
        _, stock = service.issue(
            seeded["warehouse_id"], seeded["product_id"], 5, "SO-1", None, "tester"
        )
        assert stock.quantity == 7

