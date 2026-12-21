import threading

from sqlalchemy.exc import DBAPIError

from conftest import requires_postgres
from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService
from retail_ops.purchasing.service import PurchasingService
from retail_ops.transfers.service import TransferService

CASHIER = "cashier@example.com"


def start(work, catch=ConflictError):
    result = {}

    def run():
        try:
            with session_scope() as session:
                result["value"] = work(session)
        except (catch, DBAPIError) as exc:
            result["value"] = exc

    thread = threading.Thread(target=run)
    thread.start()
    thread.join(1)
    return thread, result


def sale(session, shift_id, product_id, client_reference=None):
    return PosService(session).create_sale(
        shift_id,
        [{"product_id": product_id, "quantity": 1}],
        [{"method": "cash", "amount_minor": 500}],
        CASHIER,
        client_reference,
    )


@requires_postgres
def test_close_waits_for_open_sale(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 5, None, None, "t"
        )
        shift_id = PosService(session).open_shift(seeded["branch_id"], CASHIER, 0).id

    with session_scope() as session:
        sale(session, shift_id, seeded["product_id"])
        thread, result = start(
            lambda other: PosService(other).close_shift(shift_id, 500, CASHIER, "operator")
        )
        assert thread.is_alive()
    thread.join(10)
    shift, totals = result["value"]
    assert (totals["cash_sales_minor"], shift.variance_minor) == (500, 0)


@requires_postgres
def test_sale_is_refused_once_shift_closes(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 5, None, None, "t"
        )
        shift_id = PosService(session).open_shift(seeded["branch_id"], CASHIER, 0).id

    with session_scope() as session:
        PosService(session).close_shift(shift_id, 0, CASHIER, "operator")
        thread, result = start(lambda other: sale(other, shift_id, seeded["product_id"]))
        assert thread.is_alive()
    thread.join(10)
    assert isinstance(result["value"], ConflictError)


@requires_postgres
def test_cancel_is_refused_after_receipt(engine, seeded):
    with session_scope() as session:
        purchasing = PurchasingService(session)
        supplier = purchasing.create_supplier("SUP-1", "Delta Foods", None)
        line = {"product_id": seeded["product_id"], "quantity": 10, "unit_cost_minor": 250}
        order = purchasing.create_order(supplier.id, seeded["warehouse_id"], [line], "t")
        order_id, line_id = order.id, order.lines[0].id

    with session_scope() as session:
        PurchasingService(session).receive(
            order_id, [{"order_line_id": line_id, "quantity": 4}], "t"
        )
        thread, result = start(lambda other: PurchasingService(other).cancel(order_id))
        assert thread.is_alive()
    thread.join(10)
    assert isinstance(result["value"], ConflictError)
    with session_scope() as session:
        assert PurchasingService(session).order(order_id).status == "partially_received"


@requires_postgres
def test_retry_while_the_first_request_is_open(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 1, None, None, "t"
        )
        shift_id = PosService(session).open_shift(seeded["branch_id"], CASHIER, 0).id

    with session_scope() as session:
        first = sale(session, shift_id, seeded["product_id"], "0001").id
        thread, result = start(
            lambda other: sale(other, shift_id, seeded["product_id"], "0001").id
        )
        assert thread.is_alive()
    thread.join(10)
    assert result["value"] == first


@requires_postgres
def test_void_waits_for_close(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 5, None, None, "t"
        )
        shift_id = PosService(session).open_shift(seeded["branch_id"], CASHIER, 0).id
        sale_id = sale(session, shift_id, seeded["product_id"]).id

    with session_scope() as session:
        PosService(session).close_shift(shift_id, 500, CASHIER, "operator")
        thread, result = start(lambda other: PosService(other).void_sale(sale_id, "wrong", "a"))
        assert thread.is_alive()
    thread.join(10)
    assert isinstance(result["value"], ConflictError)


@requires_postgres
def test_opposite_line_order_does_not_deadlock(engine, seeded):
    branch, warehouse = seeded["branch_id"], seeded["warehouse_id"]
    with session_scope() as session:
        second = CatalogService(session).create_product("SUG-1", "Sugar", "unit", 500).id
        products = [seeded["product_id"], second]
        for product in products:
            InventoryService(session).receive(branch, product, 100, None, None, "t")
        shift_id = PosService(session).open_shift(branch, CASHIER, 0).id
        purchasing = PurchasingService(session)
        supplier = purchasing.create_supplier("SUP-1", "Delta Foods", None).id

        def lines(order):
            return [{"product_id": product, "quantity": 1} for product in order]

        order = purchasing.create_order(supplier, branch, lines(products), "t")
        received = [
            {"order_line_id": line.id, "quantity": 1}
            for line in sorted(order.lines, key=lambda line: -line.product_id)
        ]
        order_id = order.id
        transfer_id = TransferService(session).create(
            branch, warehouse, lines(products[::-1]), "t"
        ).id

    others = [
        lambda other: PurchasingService(other).receive(order_id, received, "t"),
        lambda other: TransferService(other).dispatch(transfer_id, "t"),
    ]
    for work in others:
        with session_scope() as session:
            inventory = InventoryService(session)
            inventory.lock(branch, products[:1])
            thread, result = start(work)
            assert thread.is_alive()
            PosService(session).create_sale(
                shift_id, lines(products), [{"method": "cash", "amount_minor": 1000}], CASHIER
            )
        thread.join(10)
        assert not isinstance(result["value"], Exception), result
