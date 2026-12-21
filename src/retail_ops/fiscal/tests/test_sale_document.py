import json
from datetime import UTC, date, datetime, timedelta

import pytest

from retail_ops.catalog.service import CatalogService
from retail_ops.core.config import Settings, get_settings
from retail_ops.core.db import session_scope
from retail_ops.core.errors import ConflictError, ValidationError
from retail_ops.fiscal.document import receipt_uuid
from retail_ops.fiscal.models import FiscalDocument, PosDevice, ProductFiscalProfile
from retail_ops.fiscal.render import render_receipt
from retail_ops.fiscal.tax import rate_of
from retail_ops.inventory.service import InventoryService
from retail_ops.pos.models import Sale
from retail_ops.pos.schemas import BuyerRequest
from retail_ops.pos.service import PosService


def add_device(session, location_id):
    session.add(PosDevice(location_id=location_id, serial_number="POS-1", status="active"))
    session.flush()


def add_profile(session, product_id, **values):
    values = {
        "tax_treatment": "standard",
        "tax_type": "T1",
        "tax_subtype": "V009",
        "item_code": "EG-1",
        "effective_from": date(2026, 1, 1),
        **values,
    }
    session.add(ProductFiscalProfile(product_id=product_id, **values))
    session.flush()


def sell_water(session, seeded, payments, quantity=2):
    InventoryService(session).receive(
        seeded["branch_id"], seeded["product_id"], 50, None, None, "t"
    )
    pos = PosService(session)
    shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
    return pos.create_sale(
        shift.id,
        [{"product_id": seeded["product_id"], "quantity": quantity}],
        [{"method": method, "amount_minor": amount} for method, amount in payments],
        "cashier@example.com",
    )


def payload_of(session, sale):
    row = session.query(FiscalDocument).filter_by(sale_id=sale.id).one()
    return json.loads(row.payload)


@pytest.fixture()
def required_mode(monkeypatch):
    monkeypatch.setattr(get_settings(), "fiscal_mode", "required")


def test_document_amounts_and_tax(engine, seeded):
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
        add_profile(session, seeded["product_id"])
        sale = sell_water(session, seeded, [("card", 1000)])
        payload = payload_of(session, sale)

        assert payload["totalAmount"] == 10.0
        assert payload["netAmount"] == payload["totalSales"] == 8.77
        assert payload["taxTotals"] == [{"taxType": "T1", "amount": 1.23}]
        assert payload["paymentMethod"] == "V"
        item = payload["itemData"][0]
        assert item["description"] == "Water 1.5 L"
        assert (item["quantity"], item["unitPrice"]) == (2, 4.385)
        assert (item["netSale"], item["total"]) == (8.77, 10.0)
        assert item["taxableItems"][0]["amount"] == 1.23

        line = sale.lines[0]
        assert (line.net_minor, line.tax_minor, line.rate_bp) == (877, 123, 1400)
        assert (line.tax_type, line.item_code) == ("T1", "EG-1")
        assert "10.00" in render_receipt(payload)


@pytest.mark.parametrize(
    "payments, code",
    [([("cash", 2000)], "C"), ([("card", 1000)], "V"), ([("cash", 500), ("card", 500)], "O")],
)
def test_payment_code(engine, seeded, payments, code):
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
        sale = sell_water(session, seeded, payments)
        assert payload_of(session, sale)["paymentMethod"] == code


def test_latest_started_profile_is_used(engine, seeded):
    with session_scope() as session:
        add_profile(session, seeded["product_id"])
        add_profile(
            session, seeded["product_id"],
            tax_treatment="reduced", effective_from=date(2026, 6, 1),
        )
        add_profile(
            session, seeded["product_id"],
            tax_treatment="exempt", effective_from=date.today() + timedelta(days=30),
        )
        assert sell_water(session, seeded, [("cash", 1000)]).lines[0].rate_bp == 500


@pytest.mark.parametrize(
    "profile",
    [
        {"tax_treatment": "table_fixed", "fixed_tax_minor": 50},
        {"tax_type": None},
        {"price_includes_tax": False},
    ],
)
def test_unusable_profile_is_not_guessed(engine, seeded, profile):
    with session_scope() as session:
        add_profile(session, seeded["product_id"], **profile)
        line = sell_water(session, seeded, [("cash", 1000)]).lines[0]
        assert (line.net_minor, line.tax_minor, line.rate_bp) == (None, None, None)


def test_required_mode_needs_device(engine, seeded, required_mode):
    with session_scope() as session:
        add_profile(session, seeded["product_id"])
    with pytest.raises(ConflictError, match="no active fiscal device"), session_scope() as session:
        sell_water(session, seeded, [("cash", 1000)])
    with session_scope() as session:
        assert session.query(Sale).count() == 0


def test_required_mode_needs_tax_profile(engine, seeded, required_mode):
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
    with pytest.raises(ConflictError, match="tax profile"), session_scope() as session:
        sell_water(session, seeded, [("cash", 1000)])


def test_fiscal_settings():
    secret = "k" * 32
    assert Settings(jwt_secret=secret).fiscal_mode == "shadow"
    with pytest.raises(ValueError):
        Settings(jwt_secret=secret, fiscal_mode="requierd")
    with pytest.raises(ValueError, match="SELLER_RIN"):
        Settings(jwt_secret=secret, fiscal_mode="required")
    Settings(
        jwt_secret=secret,
        fiscal_mode="required",
        seller_rin="1",
        seller_name="Shop",
        seller_activity_code="4711",
    )


def set_address(session, seeded):
    address = {
        "governate": "Cairo", "region_city": "Nasr City", "street": "Street", "building_number": "1"
    }
    CatalogService(session).set_address(seeded["branch_id"], address)


def test_required_mode_needs_address(engine, seeded, required_mode):
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
        add_profile(session, seeded["product_id"])
    with pytest.raises(ConflictError, match="no address"), session_scope() as session:
        sell_water(session, seeded, [("cash", 1000)])
    with session_scope() as session:
        set_address(session, seeded)
        payload = payload_of(session, sell_water(session, seeded, [("cash", 1000)]))
    assert payload["seller"]["branchAddress"] == {
        "country": "EG",
        "governate": "Cairo",
        "regionCity": "Nasr City",
        "street": "Street",
        "buildingNumber": "1",
    }
    assert payload["buyer"] == {"type": "P"}


def test_required_mode_needs_item_code(engine, seeded, required_mode):
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
        add_profile(session, seeded["product_id"], item_code="")
    with pytest.raises(ConflictError, match="tax profile"), session_scope() as session:
        sell_water(session, seeded, [("cash", 1000)])


def test_void_writes_a_return_receipt(engine, seeded):
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
        add_profile(session, seeded["product_id"])
        sale = sell_water(session, seeded, [("card", 1000)])
        PosService(session).void_sale(sale.id, "wrong item", "m@example.com", 0)
        sold, returned = (
            json.loads(row.payload)
            for row in session.query(FiscalDocument).order_by(FiscalDocument.sequence_no)
        )
    assert returned["documentType"]["receiptType"] == "r"
    assert returned["header"]["referenceUUID"] == sold["header"]["uuid"]
    assert returned["header"]["previousUUID"] == sold["header"]["uuid"]
    assert returned["header"]["uuid"] == receipt_uuid(returned)
    assert returned["totalAmount"] == sold["totalAmount"]
    assert returned["itemData"] == sold["itemData"]
    assert returned["paymentMethod"] == "C"
    assert render_receipt(returned).count("Return") == 1


def test_large_sale_needs_buyer(engine, seeded):
    buyer = {"type": "P", "id": "29001011234567", "name": "Buyer"}
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
        tv = CatalogService(session).create_product("TV", "TV", "unit", 15_000_000).id
        InventoryService(session).receive(seeded["branch_id"], tv, 5, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0).id

    def sell(buyer):
        with session_scope() as session:
            sale = PosService(session).create_sale(
                shift,
                [{"product_id": tv, "quantity": 1}],
                [{"method": "card", "amount_minor": 15_000_000}],
                "cashier@example.com",
                buyer=buyer,
            )
            return payload_of(session, sale)

    with pytest.raises(ValidationError, match="buyer"):
        sell(None)
    assert sell(buyer)["buyer"] == buyer


@pytest.mark.parametrize(
    "buyer",
    [
        {"type": "B", "name": "Company"},
        {"type": "B", "id": "12345678", "name": "Company"},
        {"type": "P", "id": "123"},
        {"type": "P", "id": "2900101123456x"},
        {"type": "F", "id": "A1"},
    ],
)
def test_buyer_is_checked(buyer):
    with pytest.raises(ValueError):
        BuyerRequest(**buyer)


def test_lines_with_different_tax(engine, seeded):
    prices = {"standard": 1140, "reduced": 1050, "exempt": 700, "zero_export": 300}
    with session_scope() as session:
        add_device(session, seeded["branch_id"])
        products = []
        for name, price in prices.items():
            product = CatalogService(session).create_product(name, name, "unit", price).id
            tax = {} if price > 1000 else {"tax_type": None, "tax_subtype": None}
            add_profile(session, product, tax_treatment=name, **tax)
            InventoryService(session).receive(seeded["branch_id"], product, 5, None, None, "t")
            products.append(product)
        no_profile = CatalogService(session).create_product("NONE", "None", "unit", 100).id
        InventoryService(session).receive(seeded["branch_id"], no_profile, 5, None, None, "t")
        pos = PosService(session)
        shift = pos.open_shift(seeded["branch_id"], "cashier@example.com", 0)
        sale = pos.create_sale(
            shift.id,
            [{"product_id": product, "quantity": 1} for product in [*products, no_profile]],
            [{"method": "cash", "amount_minor": 3290}],
            "cashier@example.com",
        )
        payload = payload_of(session, sale)
        taxes = {line.product_id: line.tax_minor for line in sale.lines}
    assert [taxes[product] for product in products] == [140, 50, 0, 0]
    assert payload["taxTotals"] == [{"taxType": "T1", "amount": 1.9}]
    assert (payload["netAmount"], payload["totalAmount"]) == (31.0, 32.9)
    slip = render_receipt(payload)
    assert "VAT 14%" in slip
    assert "VAT 5%" in slip


def test_profile_rate(engine, seeded):
    with session_scope() as session:
        add_profile(session, seeded["product_id"], rate_bp=1000)
        assert sell_water(session, seeded, [("cash", 1000)]).lines[0].rate_bp == 1000


def test_exempt_ignores_profile_rate():
    profile = ProductFiscalProfile(tax_treatment="exempt", rate_bp=1400, price_includes_tax=True)
    assert rate_of(profile) == 0


def test_only_the_active_device_of_the_branch(engine, seeded):
    with session_scope() as session:
        other = CatalogService(session).create_location("B2", "Branch 2", "branch").id
        for number, (location, status) in enumerate(
            [(other, "active"), (seeded["branch_id"], "retired")]
        ):
            session.add(PosDevice(location_id=location, serial_number=f"D{number}", status=status))
        sale = sell_water(session, seeded, [("cash", 1000)])
        assert session.query(FiscalDocument).filter_by(sale_id=sale.id).count() == 0


def test_tax_day_is_local(engine, seeded, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 6, 30, 22, 0, tzinfo=UTC).astimezone(tz)

    monkeypatch.setattr("retail_ops.pos.service.datetime", Clock)
    with session_scope() as session:
        add_profile(session, seeded["product_id"])
        add_profile(
            session, seeded["product_id"], tax_treatment="reduced", effective_from=date(2026, 7, 1)
        )
        assert sell_water(session, seeded, [("cash", 1000)]).lines[0].rate_bp == 500
