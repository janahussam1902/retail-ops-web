from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from retail_ops.core.db import session_scope
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.service import PosService
from retail_ops.reporting.service import SalesReportService


def sell(session, branch_id, product_id, quantity, method, amount):
    pos = PosService(session)
    shift = pos.current_shift(branch_id, "cashier@example.com") or pos.open_shift(
        branch_id, "cashier@example.com", 0
    )
    return pos.create_sale(
        shift.id,
        [{"product_id": product_id, "quantity": quantity}],
        [{"method": method, "amount_minor": amount}],
        "cashier@example.com",
    )


def stamp(session, sale, moment):
    sale.created_at = moment
    session.flush()


def test_cash_and_card(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 20, None, None, "t")
        cash = sell(session, seeded["branch_id"], seeded["product_id"], 2, "cash", 1000)
        sell(session, seeded["branch_id"], seeded["product_id"], 1, "card", 500)
        moment = cash.created_at
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        today = moment.astimezone(ZoneInfo("Africa/Cairo")).date()

    with session_scope() as session:
        report = SalesReportService(session).daily(today, None)
    assert report["sales_count"] == 2
    assert report["gross_minor"] == 1500
    assert report["cash_minor"] == 1000
    assert report["card_minor"] == 500
    branch = [row for row in report["locations"] if row["location_id"] == seeded["branch_id"]]
    assert len(branch) == 1
    assert branch[0]["sales_count"] == 2
    assert branch[0]["location_code"] == "B1"


def test_local_day(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(seeded["branch_id"], seeded["product_id"], 20, None, None, "t")
        before_midnight = sell(session, seeded["branch_id"], seeded["product_id"], 1, "cash", 500)
        after_midnight = sell(session, seeded["branch_id"], seeded["product_id"], 1, "cash", 500)
        stamp(session, before_midnight, datetime(2026, 12, 11, 21, 30, tzinfo=UTC))
        stamp(session, after_midnight, datetime(2026, 12, 11, 22, 30, tzinfo=UTC))

    with session_scope() as session:
        first = SalesReportService(session).daily(date(2026, 12, 11), seeded["branch_id"])
        second = SalesReportService(session).daily(date(2026, 12, 12), seeded["branch_id"])
    assert first["sales_count"] == 1
    assert first["gross_minor"] == 500
    assert second["sales_count"] == 1


def test_branch_without_sales(engine, seeded):
    from retail_ops.catalog.service import CatalogService

    with session_scope() as session:
        CatalogService(session).create_location("B7", "Branch 7", "branch")
        report = SalesReportService(session).daily(date(2026, 12, 11), None)
    codes = [row["location_code"] for row in report["locations"]]
    assert "B7" in codes
    empty = next(row for row in report["locations"] if row["location_code"] == "B7")
    assert empty["sales_count"] == 0
    assert empty["gross_minor"] == 0


def test_day_window(engine, seeded):
    with session_scope() as session:
        report = SalesReportService(session).daily(date(2026, 12, 11), None)
    assert report["timezone"] == "Africa/Cairo"
    assert report["starts_at"] < report["ends_at"]
    assert (report["ends_at"] - report["starts_at"]).total_seconds() == 86400


def test_change_is_not_counted_as_cash(engine, seeded):
    with session_scope() as session:
        InventoryService(session).receive(
            seeded["branch_id"], seeded["product_id"], 20, None, None, "t"
        )
        sell(session, seeded["branch_id"], seeded["product_id"], 1, "cash", 1000)
        sell(session, seeded["branch_id"], seeded["product_id"], 1, "card", 500)
        report = SalesReportService(session).daily(None, None)
    assert (report["gross_minor"], report["cash_minor"], report["card_minor"]) == (1000, 500, 500)


def test_voided_card_sale_and_day_end(engine, seeded):
    branch, product = seeded["branch_id"], seeded["product_id"]
    with session_scope() as session:
        InventoryService(session).receive(branch, product, 20, None, None, "t")
        voided = sell(session, branch, product, 1, "card", 500)
        PosService(session).void_sale(voided.id, "wrong item", "m@example.com")
        stamp(session, voided, datetime(2026, 12, 11, 12, 0, tzinfo=UTC))
        next_day = sell(session, branch, product, 1, "cash", 500)
        stamp(session, next_day, datetime(2026, 12, 11, 22, 0, tzinfo=UTC))

    with session_scope() as session:
        service = SalesReportService(session)
        first, second = (service.daily(date(2026, 12, day), None) for day in (11, 12))
    assert (first["sales_count"], first["card_minor"], first["voided_count"]) == (0, 0, 1)
    assert (second["sales_count"], second["voided_count"]) == (1, 0)


def test_card_sale_voided_in_cash(engine, seeded):
    branch, product = seeded["branch_id"], seeded["product_id"]
    with session_scope() as session:
        InventoryService(session).receive(branch, product, 20, None, None, "t")
        voided = sell(session, branch, product, 2, "card", 1000)
        PosService(session).void_sale(voided.id, "wrong item", "m@example.com", 300)
        sell(session, branch, product, 1, "cash", 500)
        report = SalesReportService(session).daily(None, None)
    # 700 stayed on the card machine and left the drawer
    assert (report["gross_minor"], report["card_minor"], report["cash_minor"]) == (500, 700, -200)
