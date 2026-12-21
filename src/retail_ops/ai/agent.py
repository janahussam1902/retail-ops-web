import base64
import json
from datetime import datetime

from .gemini import GeminiClient, text_of
from .tools import DECLARATIONS, ToolBox

MAX_ROUNDS = 6


def system_prompt(lang: str, today: datetime) -> str:
    return "\n".join(
        [
            f"You are the assistant inside a multi-branch retail system. Today is {today:%A %Y-%m-%d}.",
            "You can read every number in the system through the tools, open screens, and put products in the cart.",
            "Rules:",
            "- Any figure you state must come from a tool call in this conversation. Never guess numbers.",
            "- Users type fast and misspell words, mix Arabic and English, or write Egyptian Arabic. Work out what they meant; only ask back when two readings lead to different actions.",
            "- Turn relative dates (today, yesterday, this week, last month, النهارده, امبارح, الشهر اللي فات) into YYYY-MM-DD ranges yourself. Weeks start on Saturday.",
            "- When the user wants to see or go to something, call open_page as well as answering.",
            "- When asked what to do, reason from the data: compare periods, look for causes (a category, a product, an hour, stock running out) and give concrete next steps with the expected effect in EGP. No generic advice.",
            "- Money is in Egyptian pounds (EGP).",
            "- Reply in Egyptian Arabic, short and clear." if lang == "ar" else "- Reply in English, short and clear.",
            "- Plain text only: no markdown headings or tables. Short '-' lists are fine. The screen shows tables from tool results itself.",
        ]
    )


class Assistant:
    def __init__(self, client: GeminiClient, tools: ToolBox, today: datetime) -> None:
        self.client = client
        self.tools = tools
        self.today = today

    def chat(self, history: list[dict], message: str, lang: str) -> dict:
        contents = [
            {"role": "user" if turn["role"] == "user" else "model", "parts": [{"text": turn["text"]}]}
            for turn in history[-12:]
        ]
        contents.append({"role": "user", "parts": [{"text": message}]})
        actions: list[dict] = []
        blocks: list[dict] = []
        for _ in range(MAX_ROUNDS):
            answer = self.client.generate(
                contents, system_prompt(lang, self.today), DECLARATIONS, temperature=0.3
            )
            contents.append(answer)
            calls = [part["functionCall"] for part in answer["parts"] if "functionCall" in part]
            if not calls:
                return {"text": text_of(answer), "actions": actions, "blocks": blocks[-2:], "source": "gemini"}
            responses = []
            for call in calls:
                result, new_actions, new_blocks = self.tools.run(call["name"], call.get("args") or {})
                actions += new_actions
                blocks += new_blocks
                responses.append({"functionResponse": {"name": call["name"], "response": result}})
            contents.append({"role": "user", "parts": responses})
        fallback = "مقدرتش أكمّل الطلب ده، جرّب تكتبه بشكل أبسط." if lang == "ar" else "I could not finish that, try asking more simply."
        return {"text": fallback, "actions": actions, "blocks": blocks, "source": "gemini"}

    def recommend(self, dataset: dict, local: list[dict], lang: str) -> list[dict]:
        prompt = "\n".join(
            [
                "You are a retail analyst. Below is the store's data for the selected period and the previous one,",
                "plus findings a rule engine already computed. Think about causes and connections across the data",
                "(a category drop explained by one product running out, a weak hour a bundle could lift, a best seller",
                "with a thin margin). Return 4 to 7 recommendations that would raise sales or profit, most valuable first.",
                "Each must name the products, categories, hours or amounts it is about, say why using the numbers, give",
                "an action the owner can take this week, and estimate the monthly impact in EGP (impact_egp). Merge or",
                "improve the rule findings rather than repeating them, and drop weak ones.",
                "Write title, why and action in Egyptian Arabic." if lang == "ar" else "Write title, why and action in English.",
                "",
                "DATA:",
                json.dumps(compact(dataset), ensure_ascii=False),
                "",
                "RULE FINDINGS:",
                json.dumps(
                    [{"kind": r.get("kind"), "title": r.get("title"), "why": r.get("why"), "impact_egp": round((r.get("impact") or 0) / 100)} for r in local],
                    ensure_ascii=False,
                ),
            ]
        )
        schema = {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "kind": {"type": "string", "enum": ["growth", "stock", "pricing", "bundle", "timing", "cost", "product", "customer"]},
                    "title": {"type": "string"},
                    "why": {"type": "string"},
                    "action": {"type": "string"},
                    "impact_egp": {"type": "number"},
                    "confidence": {"type": "number"},
                    "page": {"type": "string", "enum": ["dashboard", "pos", "products", "inventory", "purchases", "money", "insights"]},
                },
                "required": ["kind", "title", "why", "action", "impact_egp", "confidence"],
            },
        }
        answer = self.client.generate([{"role": "user", "parts": [{"text": prompt}]}], schema=schema, temperature=0.5)
        try:
            parsed = json.loads(text_of(answer))
        except ValueError:
            return local
        out = []
        for index, r in enumerate(parsed):
            item = {
                "id": f"ai-{index}",
                "kind": r.get("kind", "growth"),
                "title": r.get("title", ""),
                "why": r.get("why", ""),
                "action": r.get("action", ""),
                "impact": max(round((r.get("impact_egp") or 0) * 100), 0),
                "confidence": min(max(float(r.get("confidence") or 0.5), 0), 1),
                "priority": 100 - index,
            }
            if r.get("page"):
                item["link"] = {"page": r["page"]}
            out.append(item)
        return out


def transcribe(client: GeminiClient, audio: bytes, mime: str, lang: str) -> str:
    instruction = (
        "Transcribe this Egyptian Arabic speech exactly as said, in Arabic script; keep English product names in English. Output only the text."
        if lang == "ar"
        else "Transcribe this speech exactly. Output only the text."
    )
    answer = client.generate(
        [{"role": "user", "parts": [{"inlineData": {"mimeType": mime, "data": base64.b64encode(audio).decode()}}, {"text": instruction}]}],
        temperature=0,
    )
    return text_of(answer)


def compact(d: dict) -> dict:
    """The dataset trimmed to what the model needs; money in EGP."""
    egp = lambda m: round(m) / 100
    days = max(d["days"], 1)

    def kpis(k: dict) -> dict:
        return {"revenue": egp(k["revenue"]), "receipts": k["orders"], "items": k["items"], "avg_receipt": egp(k["avgTicket"]), "gross_profit": egp(k["grossProfit"]), "purchases": egp(k["purchases"]), "expenses": egp(k["expenses"]), "net": egp(k["net"])}

    def product(r: dict) -> dict:
        per_day = r["qty"] / days
        return {"name": r["name"], "category": r["category"], "qty": r["qty"], "revenue": egp(r["revenue"]), "profit": egp(r["profit"]), "prev_revenue": egp(r["prevRevenue"]), "price": egp(r["price"]), "cost": egp(r["cost"]), "stock": r["stock"], "days_of_cover": round(r["stock"] / per_day) if per_day else None}

    by_hour: dict[int, int] = {}
    by_day: dict[int, int] = {}
    for c in d["hourly"]:
        by_hour[c["hour"]] = by_hour.get(c["hour"], 0) + c["revenue"]
        by_day[c["weekday"]] = by_day.get(c["weekday"], 0) + c["revenue"]
    names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    decliners = sorted(d["products"], key=lambda r: r["revenue"] - r["prevRevenue"])[:10]
    dead = sorted((r for r in d["products"] if r["stock"] > 0 and r["qty"] == 0), key=lambda r: -r["stock"] * r["cost"])[:10]
    return {
        "period": d["range"],
        "previous_period": d["previous"],
        "days": d["days"],
        "currency": "EGP",
        "current": kpis(d["kpis"]),
        "previous": kpis(d["prevKpis"]),
        "inventory_value": egp(d["inventoryValue"]),
        "top_products": [product(r) for r in d["products"][:30]],
        "biggest_decliners": [product(r) for r in decliners],
        "not_selling": [product(r) for r in dead],
        "categories": [{"category": c["category"], "revenue": egp(c["revenue"]), "profit": egp(c["profit"]), "prev_revenue": egp(c["prevRevenue"])} for c in d["categories"]],
        "bought_together": [{"a": p["aName"], "b": p["bName"], "baskets": p["together"], "lift": round(p["lift"], 1)} for p in d["pairs"]],
        "revenue_by_hour": {f"{h}:00": egp(v) for h, v in sorted(by_hour.items())},
        "revenue_by_weekday": {names[w]: egp(v) for w, v in by_day.items()},
        "payments": {k: egp(v) for k, v in d["payments"].items()},
        "expenses_by_category": [{"category": e["category"], "amount": egp(e["amount"])} for e in d["expenseCategories"]],
    }
