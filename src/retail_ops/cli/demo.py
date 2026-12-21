"""Ten weeks of believable trading for a local copy, so the dashboard and the assistant have data.

Run after `python -m retail_ops.cli.seed`. Refuses to run outside local environments or on a
database that already has sales. History is written straight to the tables with past dates;
it moves no stock and writes no receipt documents.
"""

import random
from datetime import UTC, datetime, time, timedelta

from sqlalchemy import func, select

from ..analytics.periods import today, zone
from ..catalog.models import Location
from ..catalog.service import CatalogService
from ..core.config import LOCAL_ENVIRONMENTS, get_settings
from ..core.db import session_scope
from ..finance.models import Expense
from ..fiscal import models as fiscal_models  # noqa: F401  (tills the shifts point to)
from ..inventory.service import InventoryService
from ..pos.models import Payment, Sale, SaleLine, Shift
from ..purchasing.models import GoodsReceipt
from ..purchasing.service import PurchasingService

# sku, name, category, price EGP, cost EGP, daily demand
CATALOGUE = (
    ("BEV-001", "بيبسي 1 لتر", "مشروبات", 25, 19.5, 14),
    ("BEV-002", "مياه معدنية 1.5 لتر", "مشروبات", 10, 6.8, 22),
    ("BEV-003", "عصير مانجو 1 لتر", "مشروبات", 35, 26, 6),
    ("SNK-001", "شيبسي جبنة كبير", "سناكس", 15, 11.2, 16),
    ("SNK-002", "بسكويت شوكولاتة", "سناكس", 12, 8.4, 11),
    ("DRY-001", "شاي 250 جرام", "بقالة", 48, 41, 8),
    ("DRY-002", "سكر 1 كيلو", "بقالة", 38, 34.5, 12),
    ("DRY-003", "أرز مصري 1 كيلو", "بقالة", 42, 35, 10),
    ("DRY-004", "مكرونة 400 جرام", "بقالة", 16, 11.5, 13),
    ("DRY-005", "زيت عباد الشمس 1 لتر", "بقالة", 92, 84, 6),
    ("DAI-001", "لبن كامل الدسم 1 لتر", "ألبان", 40, 33, 15),
    ("DAI-002", "جبنة بيضاء 500ج", "ألبان", 55, 42, 9),
    ("DAI-003", "زبادي", "ألبان", 9, 6.5, 18),
    ("BAK-001", "عيش فينو 5 قطع", "مخبوزات", 10, 6, 20),
    ("CLN-001", "مسحوق غسيل 2.5 كيلو", "منظفات", 185, 150, 2),
    ("CLN-004", "معطر جو", "منظفات", 75, 48, 0),
    ("CAN-001", "تونة قطع", "معلبات", 65, 50, 5),
    ("CAN-002", "فول مدمس علبة", "معلبات", 14, 10, 10),
    ("CAN-004", "زيتون مخلل برطمان", "معلبات", 48, 30, 0),
)
COMPANIONS = {"DRY-001": ("DRY-002",), "BAK-001": ("DAI-002", "CAN-002"), "SNK-001": ("BEV-001",)}
HOURS = (0, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 3, 4, 4, 3, 2, 2, 4, 6, 8, 9, 8, 5, 2)
CASHIER = "operator@retail-ops.local"
ADMIN = "admin@retail-ops.local"


def main() -> None:
    if get_settings().environment not in LOCAL_ENVIRONMENTS:
        raise SystemExit("demo data is for local environments only")
    rng = random.Random(20261220)
    with session_scope() as session:
        if session.scalar(select(func.count(Sale.id))):
            raise SystemExit("this database already has sales")
        catalog = CatalogService(session)
        inventory = InventoryService(session)
        branches = list(session.scalars(select(Location).where(Location.kind == "branch").order_by(Location.code)))
        if not branches:
            raise SystemExit("run python -m retail_ops.cli.seed first")
        products = {}
        for sku, name, category, price, cost, demand in CATALOGUE:
            product = catalog.repo.product_by_sku(sku) or catalog.create_product(
                sku, name, "unit", round(price * 100), None, round(cost * 100), category
            )
            products[sku] = (product, demand)
        for index, branch in enumerate(branches):
            for sku, (product, demand) in products.items():
                quantity = 0 if sku == "DAI-001" and index == 0 else max(round(demand * rng.uniform(5, 20)), 30 if not demand else 0)
                if quantity:
                    inventory.receive(branch.id, product.id, quantity, None, "demo opening stock", ADMIN, f"demo-{branch.code}-{sku}")

        weights = [(sku, demand) for sku, (_, demand) in products.items() if demand]
        total_weight = sum(w for _, w in weights)
        end = today()
        number = 0
        for index, branch in enumerate(branches):
            scale = 1.0 if index == 0 else 0.55
            for back in range(70, -1, -1):
                day = end - timedelta(days=back)
                opened = datetime.combine(day, time(8), tzinfo=zone()).astimezone(UTC)
                shift = Shift(location_id=branch.id, cashier_email=CASHIER, status="closed", opening_float_minor=50000,
                              opened_at=opened, closed_at=opened + timedelta(hours=15), closed_by=CASHIER)
                session.add(shift)
                session.flush()
                factor = (1.35 if day.weekday() == 4 else 0.62 if day.weekday() == 0 else 1.0) * (1.1 if back < 30 else 1.0)
                for _ in range(round(rng.uniform(110, 140) * factor * scale)):
                    hour = rng.choices(range(24), HOURS)[0]
                    moment = datetime.combine(day, time(hour, rng.randrange(60), rng.randrange(60)), tzinfo=zone())
                    if moment > datetime.now(zone()):
                        continue
                    basket: dict[str, int] = {}
                    for _ in range(1 + int(rng.random() * rng.random() * 5)):
                        r = rng.random() * total_weight
                        sku = next(s for s, w in weights if (r := r - w) <= 0)
                        if sku == "DAI-001" and back < 6 and index == 0:
                            continue
                        basket[sku] = basket.get(sku, 0) + 1
                        for companion in COMPANIONS.get(sku, ()):
                            if rng.random() < 0.45:
                                basket[companion] = basket.get(companion, 0) + 1
                    if not basket:
                        continue
                    number += 1
                    total = sum(products[s][0].price_minor * q for s, q in basket.items())
                    sale = Sale(reference=f"{branch.code}-D{number:06d}", shift_id=shift.id, location_id=branch.id,
                                cashier_email=CASHIER, total_minor=total, created_at=moment.astimezone(UTC))
                    sale.lines = [SaleLine(product_id=products[s][0].id, quantity=q, unit_price_minor=products[s][0].price_minor,
                                           line_total_minor=products[s][0].price_minor * q) for s, q in basket.items()]
                    sale.payments = [Payment(method="card" if rng.random() < 0.28 else "cash", amount_minor=total, created_at=moment.astimezone(UTC))]
                    session.add(sale)
                session.flush()

        purchasing = PurchasingService(session)
        supplier = purchasing.repo.supplier_by_code("NILE") or purchasing.create_supplier("NILE", "النيل للتوزيع", None)
        for back in range(63, -1, -7):
            lines = [{"product_id": p.id, "quantity": max(round(d * 7 * rng.uniform(0.75, 1.05)), 1), "unit_cost_minor": p.cost_minor}
                     for p, d in products.values() if d and rng.random() < 0.6]
            order = purchasing.create_order(supplier.id, branches[0].id, lines, ADMIN)
            purchasing.receive(order.id, [{"order_line_id": ln.id, "quantity": ln.quantity_ordered} for ln in order.lines], ADMIN, f"demo-po-{back}")
            receipt = session.scalar(select(GoodsReceipt).where(GoodsReceipt.order_id == order.id))
            when = datetime.combine(end - timedelta(days=back), time(10, 30), tzinfo=zone()).astimezone(UTC)
            receipt.received_at = order.created_at = when

        for months_back in range(2, -1, -1):
            first = (end.replace(day=1) - timedelta(days=31 * months_back)).replace(day=1)
            for offset, category, amount in ((0, "إيجار", 1_200_000), (4, "مرتبات", 2_400_000), (9, "كهرباء", 280_000), (14, "نقل", 90_000)):
                when = datetime.combine(first + timedelta(days=offset), time(12), tzinfo=zone())
                if when.date() <= end:
                    session.add(Expense(location_id=branches[0].id, category=category, amount_minor=amount, spent_at=when, created_by=ADMIN))
        print(f"demo data: {number} sales across {len(branches)} branches")


if __name__ == "__main__":
    main()
