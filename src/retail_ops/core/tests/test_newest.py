from retail_ops.core.db import session_scope
from retail_ops.core.newest import newest_ids
from retail_ops.inventory.models import StockMovement
from retail_ops.inventory.service import InventoryService


def test_newest_of_each_location(engine, seeded):
    branch, warehouse, product = (
        seeded[name] for name in ("branch_id", "warehouse_id", "product_id")
    )
    with session_scope() as session:
        stock = InventoryService(session)
        ids = [
            stock.receive(location, product, 1, None, None, "t")[0].id
            for location in (branch, branch, branch, warehouse, warehouse)
        ]
        both = frozenset({branch, warehouse})
        found = session.scalars(newest_ids(StockMovement, both, 2, [])).all()
        assert sorted(found) == ids[1:]
        older = newest_ids(StockMovement, both, 2, [StockMovement.id < ids[3]])
        assert sorted(session.scalars(older)) == ids[1:3]

        def listed(allowed):
            return [row.id for row in stock.movements(None, product, 3, allowed)]

        assert listed(both) == ids[:1:-1]
        assert listed(frozenset({branch})) == ids[2::-1]
        assert listed(frozenset()) == []
