import pytest

from retail_ops.catalog.service import CatalogService
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError
from retail_ops.inventory.models import StockLevel
from retail_ops.inventory.service import InventoryService


def move(seeded, **values):
    return {
        "location_id": seeded["branch_id"],
        "product_id": seeded["product_id"],
        "quantity": 5,
        "client_reference": "r-1",
        "note": "stock count",
        **values,
    }


def test_repeated_receipt_is_saved_once(client, operator_headers, seeded):
    path = "/api/v1/stock/receipts"
    first = client.post(path, json=move(seeded), headers=operator_headers).json()
    again = client.post(path, json=move(seeded), headers=operator_headers).json()
    assert first["movement"]["id"] == again["movement"]["id"]
    assert again["stock"]["quantity"] == 5

    changed = client.post(path, json=move(seeded, quantity=6), headers=operator_headers)
    assert changed.status_code == 409


@pytest.mark.parametrize("missing", ["client_reference", "note"])
@pytest.mark.parametrize("path", ["/api/v1/stock/receipts", "/api/v1/stock/issues"])
def test_manual_move_needs(client, operator_headers, seeded, path, missing):
    body = move(seeded)
    del body[missing]
    assert client.post(path, json=body, headers=operator_headers).status_code == 422


@pytest.mark.parametrize("path", ["/api/v1/stock/receipts", "/api/v1/stock/issues"])
def test_viewer_cannot_move_stock(client, viewer_headers, seeded, path):
    assert client.post(path, json=move(seeded), headers=viewer_headers).status_code == 403


def test_stock_filters_and_pages(client, admin_headers, seeded):
    with session_scope() as session:
        other = CatalogService(session).create_product("SUG-1", "Sugar", "unit", 4250).id
        inventory = InventoryService(session)
        for location in (seeded["branch_id"], seeded["warehouse_id"]):
            for product in (seeded["product_id"], other):
                inventory.receive(location, product, 3, None, None, "t")

    def rows(path, **params):
        found = client.get(path, params=params, headers=admin_headers).json()
        return {(row["location_id"], row["product_id"]) for row in found}

    branch, product = seeded["branch_id"], seeded["product_id"]
    for path in ("/api/v1/stock", "/api/v1/stock/movements"):
        assert len(rows(path)) == 4
        assert rows(path, location_id=branch) == {(branch, product), (branch, other)}
        assert rows(path, location_id=branch, product_id=product) == {(branch, product)}
    pages = [rows("/api/v1/stock", limit=3, offset=offset) for offset in (0, 3)]
    assert [len(page) for page in pages] == [3, 1]
    assert pages[0].isdisjoint(pages[1])


def test_reconciliation_finds_the_difference(engine, seeded):
    branch, warehouse, product = (
        seeded["branch_id"], seeded["warehouse_id"], seeded["product_id"],
    )
    with session_scope() as session:
        for location in (branch, warehouse):
            InventoryService(session).receive(location, product, 5, None, None, "t")
        session.query(StockLevel).filter_by(location_id=branch).one().quantity = 4
    with session_scope() as session:
        inventory = InventoryService(session)
        expected = {
            "location_id": branch,
            "product_id": product,
            "ledger_quantity": 5,
            "balance_quantity": 4,
        }
        assert inventory.reconciliation(None) == {"checked": 2, "discrepancies": [expected]}
        assert inventory.reconciliation(warehouse) == {"checked": 1, "discrepancies": []}


def test_inactive_location_is_refused(engine, seeded):
    with session_scope() as session:
        CatalogService(session).require_location(seeded["branch_id"]).is_active = False
        with pytest.raises(ConflictError):
            InventoryService(session).move(
                seeded["branch_id"], [(seeded["product_id"], 1)], "receipt", None, None, "t"
            )
