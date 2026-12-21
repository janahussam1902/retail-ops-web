"""One read of sales, purchases, expenses and stock, shaped for the dashboard, the insights and the assistant."""

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from itertools import combinations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..catalog.models import Location, Product
from ..finance.models import Expense
from ..inventory.models import StockLevel
from ..pos.models import Payment, Sale, SaleLine, SaleReturn, SaleReturnLine
from ..purchasing.models import GoodsReceipt, GoodsReceiptLine, PurchaseOrder, PurchaseOrderLine
from .models import ImportedSale
from .periods import local, local_bounds, previous_period

MAX_BASKETS = 20_000


@dataclass
class Line:
    sale_key: str
    at: datetime
    product_id: int
    quantity: int
    total: int
    pos: bool


def _empty_kpis() -> dict:
    return {
        "revenue": 0,
        "orders": 0,
        "items": 0,
        "avgTicket": 0,
        "grossProfit": 0,
        "moneyIn": 0,
        "moneyOut": 0,
        "purchases": 0,
        "expenses": 0,
        "net": 0,
    }


class AnalyticsService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def branches(self, location_id: int | None, allowed: frozenset[int] | None) -> list[int]:
        query = select(Location.id).where(Location.is_active.is_(True))
        if location_id is not None:
            query = query.where(Location.id == location_id)
        if allowed is not None:
            query = query.where(Location.id.in_(allowed))
        return list(self.session.scalars(query))

    def dataset(self, start: date, end: date, locations: list[int]) -> dict:
        prev_start, prev_end = previous_period(start, end)
        cur_from, cur_to = local_bounds(start, end)
        prev_from, _ = local_bounds(prev_start, prev_end)
        days = (end - start).days + 1

        products = {p.id: p for p in self.session.scalars(select(Product).where(Product.is_active.is_(True)))}
        costs = self._costs(products)
        lines = self._lines(prev_from, cur_to, locations)
        current = [ln for ln in lines if ln.at >= cur_from]
        previous = [ln for ln in lines if ln.at < cur_from]
        returns = self._returns(prev_from, cur_to, locations)
        purchases = self._purchases(prev_from, cur_to, locations)
        expenses = self._expenses(prev_from, cur_to, locations)
        stock = self._stock(locations)

        def kpis(rows: list[Line], window_from: datetime, window_to: datetime) -> dict:
            k = _empty_kpis()
            orders = {ln.sale_key for ln in rows}
            refunded = sum(r["total"] for r in returns if window_from <= r["at"] < window_to)
            refunded_cost = sum(
                r["quantity"] * costs.get(r["product_id"], 0)
                for r in returns
                if window_from <= r["at"] < window_to
            )
            revenue = sum(ln.total for ln in rows) - refunded
            cost = sum(ln.quantity * costs.get(ln.product_id, 0) for ln in rows) - refunded_cost
            bought = sum(p["total"] for p in purchases if window_from <= p["at"] < window_to)
            spent = sum(e["amount"] for e in expenses if window_from <= e["at"] < window_to)
            k.update(
                revenue=revenue,
                orders=len(orders),
                items=sum(ln.quantity for ln in rows),
                avgTicket=round(revenue / len(orders)) if orders else 0,
                grossProfit=revenue - cost,
                moneyIn=revenue,
                purchases=bought,
                expenses=spent,
                moneyOut=bought + spent,
                net=revenue - bought - spent,
            )
            return k

        return {
            "range": {"from": start.isoformat(), "to": end.isoformat()},
            "previous": {"from": prev_start.isoformat(), "to": prev_end.isoformat()},
            "days": days,
            "kpis": kpis(current, cur_from, cur_to),
            "prevKpis": kpis(previous, prev_from, cur_from),
            "daily": self._daily(start, end, current, returns, purchases, expenses, costs, cur_from),
            "hourly": self._hourly(current),
            "products": self._products(products, costs, stock, current, previous),
            "categories": self._categories(products, costs, current, previous),
            "pairs": self._pairs(products, current),
            "payments": self._payments(cur_from, cur_to, locations, current),
            "expenseCategories": self._expense_categories(expenses, cur_from),
            "inventoryValue": sum(max(q, 0) * costs.get(pid, 0) for pid, q in stock.items() if pid in products),
            "generatedAt": datetime.now(UTC).isoformat(),
        }

    # ---- reading ----

    def _costs(self, products: dict[int, Product]) -> dict[int, int]:
        """The cost of the latest received purchase line, else the cost on the product."""
        costs = {pid: p.cost_minor for pid, p in products.items()}
        latest = (
            select(PurchaseOrderLine.product_id, func.max(PurchaseOrderLine.id).label("line_id"))
            .where(PurchaseOrderLine.quantity_received > 0, PurchaseOrderLine.unit_cost_minor > 0)
            .group_by(PurchaseOrderLine.product_id)
            .subquery()
        )
        rows = self.session.execute(
            select(PurchaseOrderLine.product_id, PurchaseOrderLine.unit_cost_minor).join(
                latest, PurchaseOrderLine.id == latest.c.line_id
            )
        )
        for product_id, cost in rows:
            costs[product_id] = cost
        return costs

    def _lines(self, starts: datetime, ends: datetime, locations: list[int]) -> list[Line]:
        out: list[Line] = []
        pos_rows = self.session.execute(
            select(Sale.id, Sale.created_at, SaleLine.product_id, SaleLine.quantity, SaleLine.line_total_minor)
            .join(SaleLine, SaleLine.sale_id == Sale.id)
            .where(
                Sale.location_id.in_(locations),
                Sale.created_at >= starts,
                Sale.created_at < ends,
                Sale.voided_at.is_(None),
            )
        )
        for sale_id, at, product_id, quantity, total in pos_rows:
            out.append(Line(f"s{sale_id}", _aware(at), product_id, quantity, total, True))
        imported = self.session.execute(
            select(
                ImportedSale.id,
                ImportedSale.reference,
                ImportedSale.batch,
                ImportedSale.sold_at,
                ImportedSale.product_id,
                ImportedSale.quantity,
                ImportedSale.total_minor,
            ).where(
                ImportedSale.location_id.in_(locations),
                ImportedSale.sold_at >= starts,
                ImportedSale.sold_at < ends,
            )
        )
        for row_id, reference, batch, at, product_id, quantity, total in imported:
            key = f"i{batch}:{reference}" if reference else f"i{row_id}"
            out.append(Line(key, _aware(at), product_id, quantity, total, False))
        return out

    def _returns(self, starts: datetime, ends: datetime, locations: list[int]) -> list[dict]:
        rows = self.session.execute(
            select(SaleReturn.created_at, SaleLine.product_id, SaleReturnLine.quantity, SaleReturnLine.line_total_minor)
            .join(SaleReturnLine, SaleReturnLine.return_id == SaleReturn.id)
            .join(SaleLine, SaleLine.id == SaleReturnLine.sale_line_id)
            .where(
                SaleReturn.location_id.in_(locations),
                SaleReturn.created_at >= starts,
                SaleReturn.created_at < ends,
            )
        )
        return [
            {"at": _aware(at), "product_id": pid, "quantity": qty, "total": total}
            for at, pid, qty, total in rows
        ]

    def _purchases(self, starts: datetime, ends: datetime, locations: list[int]) -> list[dict]:
        rows = self.session.execute(
            select(GoodsReceipt.received_at, GoodsReceiptLine.quantity, PurchaseOrderLine.unit_cost_minor)
            .join(GoodsReceiptLine, GoodsReceiptLine.receipt_id == GoodsReceipt.id)
            .join(PurchaseOrderLine, PurchaseOrderLine.id == GoodsReceiptLine.order_line_id)
            .join(PurchaseOrder, PurchaseOrder.id == GoodsReceipt.order_id)
            .where(
                PurchaseOrder.location_id.in_(locations),
                GoodsReceipt.received_at >= starts,
                GoodsReceipt.received_at < ends,
            )
        )
        return [{"at": _aware(at), "total": qty * cost} for at, qty, cost in rows]

    def _expenses(self, starts: datetime, ends: datetime, locations: list[int]) -> list[dict]:
        rows = self.session.execute(
            select(Expense.spent_at, Expense.category, Expense.amount_minor).where(
                Expense.location_id.in_(locations), Expense.spent_at >= starts, Expense.spent_at < ends
            )
        )
        return [{"at": _aware(at), "category": category, "amount": amount} for at, category, amount in rows]

    def _stock(self, locations: list[int]) -> dict[int, int]:
        rows = self.session.execute(
            select(StockLevel.product_id, func.sum(StockLevel.quantity))
            .where(StockLevel.location_id.in_(locations))
            .group_by(StockLevel.product_id)
        )
        return {pid: int(qty or 0) for pid, qty in rows}

    # ---- shaping ----

    def _daily(self, start, end, current, returns, purchases, expenses, costs, cur_from) -> list[dict]:
        days = {}
        day = start
        while day <= end:
            days[day.isoformat()] = {"day": day.isoformat(), "revenue": 0, "orders": 0, "profit": 0, "purchases": 0, "expenses": 0}
            day += timedelta(days=1)
        orders: dict[str, set[str]] = defaultdict(set)
        for ln in current:
            key = local(ln.at).date().isoformat()
            if key in days:
                days[key]["revenue"] += ln.total
                days[key]["profit"] += ln.total - ln.quantity * costs.get(ln.product_id, 0)
                orders[key].add(ln.sale_key)
        for r in returns:
            key = local(r["at"]).date().isoformat()
            if r["at"] >= cur_from and key in days:
                days[key]["revenue"] -= r["total"]
                days[key]["profit"] -= r["total"] - r["quantity"] * costs.get(r["product_id"], 0)
        for p in purchases:
            key = local(p["at"]).date().isoformat()
            if p["at"] >= cur_from and key in days:
                days[key]["purchases"] += p["total"]
        for e in expenses:
            key = local(e["at"]).date().isoformat()
            if e["at"] >= cur_from and key in days:
                days[key]["expenses"] += e["amount"]
        for key, keys in orders.items():
            days[key]["orders"] = len(keys)
        return list(days.values())

    def _hourly(self, current: list[Line]) -> list[dict]:
        cells: dict[tuple[int, int], dict] = {}
        seen: dict[tuple[int, int], set[str]] = defaultdict(set)
        for ln in current:
            if not ln.pos:
                continue
            moment = local(ln.at)
            key = ((moment.weekday() + 1) % 7, moment.hour)  # 0 = Sunday
            cell = cells.setdefault(key, {"weekday": key[0], "hour": key[1], "revenue": 0, "orders": 0})
            cell["revenue"] += ln.total
            seen[key].add(ln.sale_key)
        for key, keys in seen.items():
            cells[key]["orders"] = len(keys)
        return list(cells.values())

    def _products(self, products, costs, stock, current, previous) -> list[dict]:
        cur: dict[int, dict] = defaultdict(lambda: {"qty": 0, "revenue": 0, "days": set(), "last": None})
        prev: dict[int, dict] = defaultdict(lambda: {"qty": 0, "revenue": 0})
        for ln in current:
            row = cur[ln.product_id]
            row["qty"] += ln.quantity
            row["revenue"] += ln.total
            row["days"].add(local(ln.at).date())
            row["last"] = max(row["last"], ln.at) if row["last"] else ln.at
        for ln in previous:
            prev[ln.product_id]["qty"] += ln.quantity
            prev[ln.product_id]["revenue"] += ln.total
        last_sold = dict(
            self.session.execute(
                select(SaleLine.product_id, func.max(Sale.created_at))
                .join(Sale, Sale.id == SaleLine.sale_id)
                .where(Sale.voided_at.is_(None))
                .group_by(SaleLine.product_id)
            ).all()
        )
        out = []
        for pid, product in products.items():
            c = cur.get(pid, {"qty": 0, "revenue": 0, "days": set(), "last": None})
            p = prev.get(pid, {"qty": 0, "revenue": 0})
            cost = costs.get(pid, 0)
            last = c["last"] or (_aware(last_sold[pid]) if last_sold.get(pid) else None)
            out.append(
                {
                    "id": pid,
                    "name": product.name,
                    "category": product.category,
                    "qty": c["qty"],
                    "revenue": c["revenue"],
                    "profit": c["revenue"] - c["qty"] * cost,
                    "prevQty": p["qty"],
                    "prevRevenue": p["revenue"],
                    "stock": stock.get(pid, 0),
                    "minStock": 0,
                    "price": product.price_minor,
                    "cost": cost,
                    "lastSold": last.isoformat() if last else None,
                    "daysSold": len(c["days"]),
                }
            )
        return sorted(out, key=lambda r: r["revenue"], reverse=True)

    def _categories(self, products, costs, current, previous) -> list[dict]:
        cur: dict[str, dict] = defaultdict(lambda: {"revenue": 0, "profit": 0})
        prev: dict[str, int] = defaultdict(int)
        name = lambda pid: (products[pid].category or "—") if pid in products else "—"
        for ln in current:
            row = cur[name(ln.product_id)]
            row["revenue"] += ln.total
            row["profit"] += ln.total - ln.quantity * costs.get(ln.product_id, 0)
        for ln in previous:
            prev[name(ln.product_id)] += ln.total
        rows = [
            {"category": key, "revenue": v["revenue"], "profit": v["profit"], "prevRevenue": prev.get(key, 0)}
            for key, v in cur.items()
        ]
        return sorted(rows, key=lambda r: r["revenue"], reverse=True)

    def _pairs(self, products, current) -> list[dict]:
        baskets: dict[str, set[int]] = defaultdict(set)
        for ln in current:
            if ln.pos and len(baskets) < MAX_BASKETS:
                baskets[ln.sale_key].add(ln.product_id)
        total = len(baskets)
        if total < 20:
            return []
        single: dict[int, int] = defaultdict(int)
        together: dict[tuple[int, int], int] = defaultdict(int)
        for basket in baskets.values():
            items = sorted(basket)
            for pid in items:
                single[pid] += 1
            if len(items) <= 25:
                for pair in combinations(items, 2):
                    together[pair] += 1
        out = []
        for (a, b), count in together.items():
            if count < 3:
                continue
            lift = count * total / (single[a] * single[b])
            if lift > 1.2:
                out.append(
                    {
                        "a": a,
                        "b": b,
                        "aName": products[a].name if a in products else "",
                        "bName": products[b].name if b in products else "",
                        "together": count,
                        "lift": lift,
                    }
                )
        out.sort(key=lambda p: p["together"] * math.log(p["lift"]), reverse=True)
        return out[:12]

    def _payments(self, starts, ends, locations, current) -> dict:
        card = self.session.scalar(
            select(func.coalesce(func.sum(Payment.amount_minor), 0))
            .join(Sale, Sale.id == Payment.sale_id)
            .where(
                Payment.method == "card",
                Sale.location_id.in_(locations),
                Sale.created_at >= starts,
                Sale.created_at < ends,
                Sale.voided_at.is_(None),
            )
        )
        imported_card = self.session.scalar(
            select(func.coalesce(func.sum(ImportedSale.total_minor), 0)).where(
                ImportedSale.payment == "card",
                ImportedSale.location_id.in_(locations),
                ImportedSale.sold_at >= starts,
                ImportedSale.sold_at < ends,
            )
        )
        revenue = sum(ln.total for ln in current)
        card_total = int(card or 0) + int(imported_card or 0)
        return {"cash": max(revenue - card_total, 0), "card": card_total}

    def _expense_categories(self, expenses, cur_from) -> list[dict]:
        totals: dict[str, int] = defaultdict(int)
        for e in expenses:
            if e["at"] >= cur_from:
                totals[e["category"]] += e["amount"]
        return [{"category": c, "amount": a} for c, a in sorted(totals.items(), key=lambda x: -x[1])]


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)
