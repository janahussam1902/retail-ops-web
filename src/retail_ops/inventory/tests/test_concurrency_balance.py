import threading

from sqlalchemy import func, select

from retail_ops.core.db import session_scope
from retail_ops.inventory.models import StockMovement
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService
from retail_ops.transfers.service import TransferService

CASHIER = "cashier@example.com"


def run_together(work):
    barrier = threading.Barrier(2, timeout=10)
    results = [None, None]

    def wrapped(index, fn):
        barrier.wait()
        try:
            results[index] = fn()
        except Exception as exc:  # noqa: BLE001
            results[index] = exc

    threads = [threading.Thread(target=wrapped, args=(i, fn)) for i, fn in enumerate(work)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    return results


def assert_both_succeeded(results):
    failures = [result for result in results if isinstance(result, Exception)]
    assert not failures, failures


def balance_and_ledger(location_id, product_id):
    with session_scope() as session:
        row = InventoryService(session).repo.stock_row(location_id, product_id)
        ledger = session.scalar(
            select(func.coalesce(func.sum(StockMovement.quantity_delta), 0)).where(
                StockMovement.location_id == location_id,
                StockMovement.product_id == product_id,
            )
        )
        return row.quantity, ledger


def test_concurrent_sales(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 50, None, None, "tester"
        )
        shift_id = PosService(session).open_shift(seeded["branch_id"], CASHIER, 0).id

    def sell():
        def run():
            with session_scope() as session:
                return PosService(session).create_sale(
                    shift_id,
                    [{"product_id": seeded["product_id"], "quantity": 1}],
                    [{"method": "cash", "amount_minor": 500}],
                    CASHIER,
                )

        return run

    results = run_together([sell(), sell()])
    assert_both_succeeded(results)

    quantity, ledger = balance_and_ledger(seeded["branch_id"], seeded["product_id"])
    assert quantity == ledger
    assert quantity == 48


def test_concurrent_dispatches(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 50, None, None, "tester"
        )
        transfers = TransferService(session)
        transfer_ids = [
            transfers.create(
                seeded["branch_id"],
                seeded["warehouse_id"],
                [{"product_id": seeded["product_id"], "quantity": 1}],
                "tester",
            ).id
            for _ in range(2)
        ]

    def dispatch(transfer_id):
        def run():
            with session_scope() as session:
                return TransferService(session).dispatch(transfer_id, "tester")

        return run

    results = run_together([dispatch(transfer_ids[0]), dispatch(transfer_ids[1])])
    assert_both_succeeded(results)

    quantity, ledger = balance_and_ledger(seeded["branch_id"], seeded["product_id"])
    assert quantity == ledger
    assert quantity == 48
