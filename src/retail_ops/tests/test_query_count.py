import pytest
from sqlalchemy import event

from conftest import requires_postgres
from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.returns import ReturnService
from retail_ops.pos.service import PosService
from retail_ops.purchasing.service import PurchasingService
from retail_ops.transfers.service import TransferService


@pytest.fixture()
def statements(engine):
    log = []
    listener = (engine, "before_cursor_execute", lambda *args: log.append(args[2]))
    event.listen(*listener)
    yield log
    event.remove(*listener)


# SQLite inserts the ledger rows one by one
@requires_postgres
def test_statements_do_not_grow_with_lines(seeded, statements):
    branch, warehouse = seeded["branch_id"], seeded["warehouse_id"]
    with session_scope() as session:
        catalog = CatalogService(session)
        products = [catalog.create_product(f"P{n}", "p", "unit", 100).id for n in range(40)]
        for product in products:
            InventoryService(session).receive(branch, product, 50, None, None, "t")
        shift = PosService(session).open_shift(branch, "c@example.com", 0).id
        supplier = PurchasingService(session).create_supplier("S", "Supplier", None).id

    def count(work):
        statements.clear()
        with session_scope() as session:
            result = work(session)
        return len(statements), result

    def run(products):
        lines = [{"product_id": product, "quantity": 1} for product in products]
        cash = [{"method": "cash", "amount_minor": 100 * len(products)}]
        counts = {}
        counts["sale"], sale = count(
            lambda s: PosService(s).create_sale(shift, lines, cash, "c@example.com").id
        )
        counts["void"], _ = count(lambda s: PosService(s).void_sale(sale, "wrong", "t"))
        with session_scope() as session:
            sold = PosService(session).create_sale(shift, lines, cash, "c@example.com")
            sold, back = sold.id, [{"sale_line_id": line.id, "quantity": 1} for line in sold.lines]
        counts["return"], _ = count(
            lambda s: ReturnService(s).create(sold, shift, back, "damaged", f"r{sold}", "t").id
        )
        counts["transfer"], transfer = count(
            lambda s: TransferService(s).create(branch, warehouse, lines, "t").id
        )
        counts["dispatch"], _ = count(lambda s: TransferService(s).dispatch(transfer, "t"))
        counts["receive"], _ = count(lambda s: TransferService(s).receive(transfer, "t"))
        counts["order"], order = count(
            lambda s: [
                (line.order_id, line.id)
                for line in PurchasingService(s).create_order(supplier, branch, lines, "t").lines
            ]
        )
        received = [{"order_line_id": line, "quantity": 1} for _, line in order]
        counts["goods receipt"], _ = count(
            lambda s: PurchasingService(s).receive(order[0][0], received, "t")
        )
        return counts

    assert run(products[:30]) == run(products[30:31])


def test_sales_list_does_not_grow(client, admin_headers, seeded, statements):
    cash = [{"method": "cash", "amount_minor": 500}]

    def sell(times):
        with session_scope() as session:
            pos = PosService(session)
            for _ in range(times):
                pos.create_sale(shift, [{"product_id": product, "quantity": 1}], cash, "c")

    def listed():
        statements.clear()
        rows = client.get("/api/v1/pos/sales", headers=admin_headers).json()
        return len(rows), len(statements)

    with session_scope() as session:
        product = CatalogService(session).create_product("P", "p", "unit", 500).id
        InventoryService(session).receive(seeded["branch_id"], product, 50, None, None, "t")
        shift = PosService(session).open_shift(seeded["branch_id"], "c", 0).id
    sell(1)
    one = listed()
    sell(19)
    assert one == (1, one[1])
    assert listed() == (20, one[1])
