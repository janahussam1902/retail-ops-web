import json
from datetime import date

import pytest

from conftest import requires_postgres
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError, ValidationError
from retail_ops.fiscal.models import FiscalDocument, PosDevice, ProductFiscalProfile
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.returns import ReturnService, _share
from retail_ops.pos.service import PosService
from retail_ops.pos.tests.test_locking import start

CASHIER = "operator@example.com"


@pytest.fixture()
def sold(engine, seeded):
    """Three units sold for 15.00, 5.00 of it by card, in a shift that is closed now."""
    branch, product = seeded["branch_id"], seeded["product_id"]
    with session_scope() as session:
        InventoryService(session).receive(branch, product, 10, None, None, "t")
        session.add(PosDevice(location_id=branch, serial_number="POS-1"))
        session.add(
            ProductFiscalProfile(
                product_id=product, tax_treatment="standard", tax_type="T1", tax_subtype="V009",
                item_code="EG-1", effective_from=date(2026, 1, 1),
            )
        )
        pos = PosService(session)
        shift = pos.open_shift(branch, CASHIER, 0)
        saved = pos.create_sale(
            shift.id,
            [{"product_id": product, "quantity": 3}],
            [{"method": "cash", "amount_minor": 1000}, {"method": "card", "amount_minor": 500}],
            CASHIER,
        )
        pos.close_shift(shift.id, 1000, CASHIER, "operator")
        shift = pos.open_shift(branch, CASHIER, 2000)
        return {"id": saved.id, "line": saved.lines[0].id, "shift": shift.id}


def give_back(client, headers, sold, quantity=1, reference="r1", **values):
    body = {
        "client_reference": reference,
        "shift_id": sold["shift"],
        "lines": [{"sale_line_id": sold["line"], "quantity": quantity}],
        "reason": "damaged",
        **values,
    }
    return client.post(f"/api/v1/pos/sales/{sold['id']}/returns", json=body, headers=headers)


def documents(sold):
    with session_scope() as session:
        rows = session.query(FiscalDocument).filter_by(sale_id=sold["id"]).order_by("id")
        return [(row.kind, json.loads(row.payload)) for row in rows]


def test_return_in_parts(client, admin_headers, seeded, sold):
    first = give_back(client, admin_headers, sold).json()
    assert (first["reference"], first["total_minor"]) == ("B1-R000001", 500)
    assert (first["refund_card_minor"], first["refund_cash_minor"]) == (500, 0)
    second = give_back(client, admin_headers, sold, 2, "r2").json()
    assert (second["refund_card_minor"], second["refund_cash_minor"]) == (0, 1000)
    assert give_back(client, admin_headers, sold, 1, "r3").status_code == 422

    listed = client.get(f"/api/v1/pos/sales/{sold['id']}/returns", headers=admin_headers).json()
    assert [row["id"] for row in listed] == [first["id"], second["id"]]
    stock = client.get("/api/v1/stock", headers=admin_headers).json()
    assert [row["quantity"] for row in stock] == [10]

    closed = client.post(
        f"/api/v1/pos/shifts/{sold['shift']}/close",
        json={"closing_count_minor": 1000, "reason": "end of day"},
        headers=admin_headers,
    ).json()
    assert closed["cash_returned_minor"] == 1000
    assert (closed["expected_cash_minor"], closed["variance_minor"]) == (1000, 0)


def test_return_receipts(client, admin_headers, sold):
    give_back(client, admin_headers, sold)
    give_back(client, admin_headers, sold, 2, "r2")
    (_, original), *returns = documents(sold)
    assert [kind for kind, _ in returns] == ["return", "return"]
    for _, payload in returns:
        assert payload["header"]["referenceUUID"] == original["header"]["uuid"]
    assert returns[1][1]["header"]["previousUUID"] == returns[0][1]["header"]["uuid"]
    assert [payload["paymentMethod"] for _, payload in returns] == ["V", "C"]
    for field in ("totalAmount", "netAmount"):
        assert sum(payload[field] for _, payload in returns) == pytest.approx(original[field])


def test_retry_returns_once(client, admin_headers, sold):
    first = give_back(client, admin_headers, sold)
    assert give_back(client, admin_headers, sold).json()["id"] == first.json()["id"]
    assert give_back(client, admin_headers, sold, 2).status_code == 409
    assert give_back(client, admin_headers, sold, refund_card_minor=1).status_code == 409


def test_refund_limits(client, admin_headers, sold):
    assert give_back(client, admin_headers, sold, 2, refund_card_minor=501).status_code == 422
    partly = give_back(client, admin_headers, sold, refund_card_minor=200).json()
    assert partly["refund_cash_minor"] == 300
    assert give_back(client, admin_headers, sold, 2, "r2").json()["refund_card_minor"] == 300


def test_same_line_twice_in_one_return(client, admin_headers, sold):
    lines = [{"sale_line_id": sold["line"], "quantity": 2}] * 2
    assert give_back(client, admin_headers, sold, lines=lines).status_code == 422


def test_who_can_return(client, operator_headers, viewer_headers, sold):
    for headers in (operator_headers, viewer_headers):
        assert give_back(client, headers, sold).status_code == 403


def test_return_needs_open_shift(client, admin_headers, sold):
    with session_scope() as session:
        PosService(session).close_shift(sold["shift"], 0, CASHIER, "operator")
    assert give_back(client, admin_headers, sold).status_code == 409


def test_shift_of_another_branch(client, admin_headers, sold):
    from retail_ops.catalog.service import CatalogService

    with session_scope() as session:
        other = CatalogService(session).create_location("B2", "Branch 2", "branch").id
        shift = PosService(session).open_shift(other, CASHIER, 0).id
    assert give_back(client, admin_headers, sold, shift_id=shift).status_code == 422


def test_void_and_return_exclude_each_other(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 10, None, None, "t"
        )
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], CASHIER, 0).id

        def sell():
            return pos.create_sale(
                shift,
                [{"product_id": seeded["product_id"], "quantity": 1}],
                [{"method": "cash", "amount_minor": 500}],
                CASHIER,
            )

        def back(sold):
            lines = [{"sale_line_id": sold.lines[0].id, "quantity": 1}]
            ReturnService(session).create(sold.id, shift, lines, "damaged", f"r{sold.id}", "t")

        returned, voided = sell(), sell()
        back(returned)
        with pytest.raises(ConflictError):
            pos.void_sale(returned.id, "wrong", "t")
        pos.void_sale(voided.id, "wrong", "t")
        with pytest.raises(ConflictError):
            back(voided)


@requires_postgres
def test_two_returns_at_once(engine, sold):
    lines = [{"sale_line_id": sold["line"], "quantity": 2}]

    def back(session, reference):
        return ReturnService(session).create(
            sold["id"], sold["shift"], lines, "damaged", reference, "t"
        )

    with session_scope() as session:
        back(session, "a")
        thread, result = start(lambda other: back(other, "b"), catch=ValidationError)
        assert thread.is_alive()
    thread.join(10)
    assert isinstance(result["value"], ValidationError)


@pytest.mark.parametrize("amount, quantity", [(100, 3), (877, 2), (1, 5), (999_999, 7)])
def test_parts_add_up(amount, quantity):
    parts = [_share(amount, quantity, before, 1) for before in range(quantity)]
    assert sum(parts) == amount
    assert min(parts) >= 0


def test_returns_in_daily_report(client, admin_headers, sold):
    give_back(client, admin_headers, sold, 2)
    report = client.get("/api/v1/reports/sales/daily", headers=admin_headers).json()
    assert (report["sales_count"], report["gross_minor"]) == (1, 1500)
    assert (report["returns_count"], report["returned_minor"]) == (1, 1000)
    assert (report["returned_card_minor"], report["returned_cash_minor"]) == (500, 500)
