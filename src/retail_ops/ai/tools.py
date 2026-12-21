"""What the assistant can read and do. Reads go through the same analytics the dashboard uses."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..analytics.periods import today
from ..analytics.service import AnalyticsService
from ..catalog.models import Product
from ..pos.models import Sale
from .search import rank_products

PAGES = ["dashboard", "pos", "products", "inventory", "purchases", "money", "insights", "import", "settings"]
RANGE = {
    "from": {"type": "string", "description": "First day, YYYY-MM-DD. Defaults to 29 days before `to`."},
    "to": {"type": "string", "description": "Last day, YYYY-MM-DD. Defaults to today."},
}

DECLARATIONS = [
    {"name": "sales_summary", "description": "Revenue, receipts, average receipt, items, gross profit, money in and out for a period, with the previous period of the same length.", "parameters": {"type": "object", "properties": RANGE}},
    {
        "name": "top_products",
        "description": "Best or worst selling products in a period by revenue, quantity or profit, optionally in one category.",
        "parameters": {"type": "object", "properties": {**RANGE, "sort_by": {"type": "string", "enum": ["revenue", "quantity", "profit"]}, "order": {"type": "string", "enum": ["best", "worst"]}, "limit": {"type": "integer"}, "category": {"type": "string"}}},
    },
    {"name": "find_products", "description": "Look up products by name, SKU or barcode. Tolerates misspellings. Returns price, cost and stock.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "product_performance", "description": "Sales of one product in a period against the previous period, its margin, stock and days of cover.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, **RANGE}, "required": ["query"]}},
    {"name": "stock_alerts", "description": "Products out of stock, products that will run out within a week at the current pace, and stock that has not sold for 30 days.", "parameters": {"type": "object", "properties": {}}},
    {"name": "money_flow", "description": "Money that came in (sales) and went out (purchases and expenses by category) in a period.", "parameters": {"type": "object", "properties": RANGE}},
    {"name": "category_breakdown", "description": "Revenue and profit by category with the change from the previous period.", "parameters": {"type": "object", "properties": RANGE}},
    {"name": "peak_hours", "description": "Busiest and quietest hours and weekdays by revenue.", "parameters": {"type": "object", "properties": RANGE}},
    {"name": "bought_together", "description": "Pairs of products bought in the same basket more often than chance.", "parameters": {"type": "object", "properties": RANGE}},
    {"name": "recent_sales", "description": "The latest receipts.", "parameters": {"type": "object", "properties": {"limit": {"type": "integer"}}}},
    {"name": "open_page", "description": "Open a screen of the app for the user.", "parameters": {"type": "object", "properties": {"page": {"type": "string", "enum": PAGES}, "search": {"type": "string"}}, "required": ["page"]}},
    {"name": "add_to_cart", "description": "Put a product in the cart of the point-of-sale screen and open it.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "quantity": {"type": "number"}}, "required": ["query"]}},
    {"name": "set_appearance", "description": "Switch dark or light mode, or the interface language.", "parameters": {"type": "object", "properties": {"theme": {"type": "string", "enum": ["light", "dark", "system"]}, "language": {"type": "string", "enum": ["ar", "en"]}}}},
]


def egp(minor: float) -> float:
    return round(minor) / 100


def pct(now: float, before: float) -> float | None:
    return round((now - before) / before * 100, 1) if before else None


def _range(args: dict) -> tuple[date, date]:
    def parse(value) -> date | None:
        try:
            return date.fromisoformat(str(value))
        except ValueError:
            return None

    end = parse(args.get("to")) or today()
    start = parse(args.get("from")) or end - timedelta(days=29)
    return (start, end) if start <= end else (end, start)


class ToolBox:
    def __init__(self, session: Session, locations: list[int]) -> None:
        self.session = session
        self.locations = locations
        self.analytics = AnalyticsService(session)
        self._cache: dict[tuple[date, date], dict] = {}

    def data(self, start: date, end: date) -> dict:
        key = (start, end)
        if key not in self._cache:
            self._cache[key] = self.analytics.dataset(start, end, self.locations)
        return self._cache[key]

    def run(self, name: str, args: dict) -> tuple[dict, list[dict], list[dict]]:
        """Returns the result for the model, actions for the screen and tables to show."""
        handler = getattr(self, f"tool_{name}", None)
        if handler is None:
            return {"error": f"unknown tool {name}"}, [], []
        return handler(args)

    def tool_sales_summary(self, args):
        start, end = _range(args)
        d = self.data(start, end)
        money = lambda k: {
            "revenue": egp(k["revenue"]), "receipts": k["orders"], "items": k["items"],
            "average_receipt": egp(k["avgTicket"]), "gross_profit": egp(k["grossProfit"]),
            "money_in": egp(k["moneyIn"]), "money_out": egp(k["moneyOut"]), "net": egp(k["net"]),
        }
        k, p = d["kpis"], d["prevKpis"]
        return {
            "range": d["range"], "currency": "EGP", "current": money(k), "previous": money(p),
            "change_percent": {"revenue": pct(k["revenue"], p["revenue"]), "receipts": pct(k["orders"], p["orders"]), "profit": pct(k["grossProfit"], p["grossProfit"])},
        }, [], []

    def tool_top_products(self, args):
        start, end = _range(args)
        key = {"quantity": "qty", "profit": "profit"}.get(args.get("sort_by"), "revenue")
        worst = args.get("order") == "worst"
        limit = min(max(int(args.get("limit") or 10), 1), 50)
        rows = self.data(start, end)["products"]
        category = str(args.get("category") or "").strip().lower()
        if category:
            rows = [r for r in rows if category in r["category"].lower()]
        if worst:
            rows = [r for r in rows if r["stock"] > 0 or r["qty"] > 0]
        rows = sorted(rows, key=lambda r: r[key], reverse=not worst)[:limit]
        return (
            {"products": [{"name": r["name"], "category": r["category"], "quantity": r["qty"], "revenue": egp(r["revenue"]), "profit": egp(r["profit"]), "stock": r["stock"]} for r in rows]},
            [],
            [{"kind": "table", "columns": ["name", "qty", "revenue", "profit"], "rows": [[r["name"], r["qty"], egp(r["revenue"]), egp(r["profit"])] for r in rows]}],
        )

    def _products(self) -> list[Product]:
        return list(self.session.scalars(select(Product).where(Product.is_active.is_(True))))

    def tool_find_products(self, args):
        found = rank_products(self._products(), str(args.get("query", "")))[:10]
        stock = {r["id"]: r["stock"] for r in self.data(today() - timedelta(days=29), today())["products"]}
        return (
            {"products": [{"id": p.id, "name": p.name, "sku": p.sku, "barcode": p.barcode, "category": p.category, "price": egp(p.price_minor), "cost": egp(p.cost_minor), "stock": stock.get(p.id, 0)} for p in found]},
            [],
            [{"kind": "table", "columns": ["name", "price", "stock"], "rows": [[p.name, egp(p.price_minor), stock.get(p.id, 0)] for p in found]}] if found else [],
        )

    def tool_product_performance(self, args):
        found = rank_products(self._products(), str(args.get("query", "")))
        if not found:
            return {"error": "no product matches"}, [], []
        start, end = _range(args)
        d = self.data(start, end)
        stat = next((r for r in d["products"] if r["id"] == found[0].id), None) or {}
        per_day = (stat.get("qty") or 0) / d["days"]
        price, cost = found[0].price_minor, stat.get("cost", found[0].cost_minor)
        return {
            "name": found[0].name, "range": d["range"], "quantity": stat.get("qty", 0), "revenue": egp(stat.get("revenue", 0)),
            "profit": egp(stat.get("profit", 0)), "previous_quantity": stat.get("prevQty", 0), "price": egp(price), "cost": egp(cost),
            "margin_percent": round((price - cost) / price * 100, 1) if price else None, "stock": stat.get("stock", 0),
            "days_of_cover": round(stat.get("stock", 0) / per_day) if per_day else None, "last_sold": stat.get("lastSold"),
        }, [], []

    def tool_stock_alerts(self, args):
        d = self.data(today() - timedelta(days=29), today())
        rows = d["products"]
        cover = lambda r: r["stock"] / (r["qty"] / 30) if r["qty"] else float("inf")
        out = [r for r in rows if r["stock"] <= 0 and (r["qty"] or r["prevQty"])]
        running = sorted((r for r in rows if r["stock"] > 0 and cover(r) < 7), key=cover)
        dead = sorted((r for r in rows if r["stock"] > 0 and r["qty"] == 0), key=lambda r: -r["stock"] * r["cost"])
        return (
            {
                "out_of_stock": [{"name": r["name"]} for r in out[:20]],
                "running_out_within_7_days": [{"name": r["name"], "stock": r["stock"], "days_left": round(cover(r), 1)} for r in running[:20]],
                "not_sold_30_days": [{"name": r["name"], "stock": r["stock"], "tied_up": egp(r["stock"] * r["cost"])} for r in dead[:20]],
            },
            [],
            [{"kind": "table", "columns": ["name", "stock", "days"], "rows": [[r["name"], r["stock"], round(cover(r), 1)] for r in running[:8]]}] if running else [],
        )

    def tool_money_flow(self, args):
        start, end = _range(args)
        d = self.data(start, end)
        k = d["kpis"]
        return (
            {
                "range": d["range"], "money_in": egp(k["moneyIn"]), "purchases": egp(k["purchases"]), "expenses": egp(k["expenses"]),
                "money_out": egp(k["moneyOut"]), "net": egp(k["net"]), "gross_profit": egp(k["grossProfit"]),
                "expenses_by_category": [{"category": e["category"], "amount": egp(e["amount"])} for e in d["expenseCategories"]],
                "payments": {m: egp(v) for m, v in d["payments"].items()},
            },
            [],
            [{"kind": "metrics", "metrics": [{"label": "in", "value": str(egp(k["moneyIn"]))}, {"label": "out", "value": str(egp(k["moneyOut"]))}, {"label": "net", "value": str(egp(k["net"]))}]}],
        )

    def tool_category_breakdown(self, args):
        start, end = _range(args)
        d = self.data(start, end)
        return {"range": d["range"], "categories": [{"category": c["category"], "revenue": egp(c["revenue"]), "profit": egp(c["profit"]), "change_percent": pct(c["revenue"], c["prevRevenue"])} for c in d["categories"]]}, [], []

    def tool_peak_hours(self, args):
        start, end = _range(args)
        hours: dict[int, int] = {}
        days: dict[int, int] = {}
        for c in self.data(start, end)["hourly"]:
            hours[c["hour"]] = hours.get(c["hour"], 0) + c["revenue"]
            days[c["weekday"]] = days.get(c["weekday"], 0) + c["revenue"]
        names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
        return {
            "hours": [{"hour": f"{h}:00", "revenue": egp(v)} for h, v in sorted(hours.items(), key=lambda x: -x[1])],
            "weekdays": [{"day": names[w], "revenue": egp(v)} for w, v in sorted(days.items(), key=lambda x: -x[1])],
        }, [], []

    def tool_bought_together(self, args):
        start, end = _range(args)
        return {"pairs": [{"a": p["aName"], "b": p["bName"], "baskets": p["together"], "lift": round(p["lift"], 1)} for p in self.data(start, end)["pairs"]]}, [], []

    def tool_recent_sales(self, args):
        limit = min(int(args.get("limit") or 10), 30)
        sales = self.session.scalars(select(Sale).where(Sale.location_id.in_(self.locations)).order_by(Sale.id.desc()).limit(limit))
        return {"sales": [{"reference": s.reference, "at": s.created_at.isoformat(), "total": egp(s.total_minor), "voided": s.voided_at is not None, "lines": [f"{ln.quantity} x {ln.product.name}" for ln in s.lines]} for s in sales]}, [], []

    def tool_open_page(self, args):
        page = args.get("page") if args.get("page") in PAGES else "dashboard"
        action = {"type": "navigate", "page": page}
        if args.get("search"):
            action["params"] = {"search": str(args["search"])}
        return {"opened": page}, [action], []

    def tool_add_to_cart(self, args):
        found = rank_products(self._products(), str(args.get("query", "")))
        if not found:
            return {"error": "no product matches"}, [], []
        quantity = float(args.get("quantity") or 1)
        quantity = quantity if quantity > 0 else 1
        product = found[0]
        return (
            {"added": product.name, "quantity": quantity, "price": egp(product.price_minor)},
            [{"type": "navigate", "page": "pos"}, {"type": "add_to_cart", "productId": product.id, "qty": quantity}],
            [],
        )

    def tool_set_appearance(self, args):
        actions = []
        if args.get("theme") in ("light", "dark", "system"):
            actions.append({"type": "set_theme", "mode": args["theme"]})
        if args.get("language") in ("ar", "en"):
            actions.append({"type": "set_language", "lang": args["language"]})
        return {"done": True}, actions, []

