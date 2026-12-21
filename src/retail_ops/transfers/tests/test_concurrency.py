import pytest

from conftest import requires_postgres
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError
from retail_ops.inventory.service import InventoryService
from retail_ops.transfers.service import TransferService


def dispatched_transfer(seeded, quantity=10, stock=30):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], stock, None, None, "tester"
        )
        service = TransferService(session)
        transfer = service.create(
            seeded["branch_id"],
            seeded["warehouse_id"],
            [{"product_id": seeded["product_id"], "quantity": quantity}],
            "tester",
        )
        service.dispatch(transfer.id, "tester")
        return transfer.id


def test_receive_twice(engine, seeded):
    transfer_id = dispatched_transfer(seeded)

    with session_scope() as first:
        stale = TransferService(first).transfer(transfer_id)
        assert stale.status == "in_transit"

        with session_scope() as second:
            TransferService(second).receive(transfer_id, "second")

        with pytest.raises(ConflictError):
            TransferService(first).receive(transfer_id, "first")

    with session_scope() as session:
        warehouse = InventoryService(session).repo.stock_row(
            seeded["warehouse_id"], seeded["product_id"]
        )
        assert warehouse.quantity == 10


def test_dispatch_twice(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 30, None, None, "tester"
        )
        service = TransferService(session)
        transfer = service.create(
            seeded["branch_id"],
            seeded["warehouse_id"],
            [{"product_id": seeded["product_id"], "quantity": 10}],
            "tester",
        )
        transfer_id = transfer.id

    with session_scope() as first:
        stale = TransferService(first).transfer(transfer_id)
        assert stale.status == "ready"

        with session_scope() as second:
            TransferService(second).dispatch(transfer_id, "second")

        with pytest.raises(ConflictError):
            TransferService(first).dispatch(transfer_id, "first")

    with session_scope() as session:
        branch = InventoryService(session).repo.stock_row(
            seeded["branch_id"], seeded["product_id"]
        )
        assert branch.quantity == 20


@requires_postgres
def test_concurrent_receive(engine, seeded):
    from concurrent.futures import ThreadPoolExecutor

    transfer_id = dispatched_transfer(seeded)

    def receive(actor):
        from retail_ops.core.db import session_scope
        from retail_ops.core.errors import ConflictError
        from retail_ops.transfers.service import TransferService

        try:
            with session_scope() as session:
                TransferService(session).receive(transfer_id, actor)
                return "received"
        except ConflictError:
            return "refused"

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(receive, ["a", "b"]))

    assert sorted(results) == ["received", "refused"]

    with session_scope() as session:
        warehouse = InventoryService(session).repo.stock_row(
            seeded["warehouse_id"], seeded["product_id"]
        )
        assert warehouse.quantity == 10

