import csv
import io
import re
import uuid
from datetime import date, datetime, time
from typing import Any

from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..analytics.models import ImportedSale
from ..analytics.periods import zone
from ..catalog.models import Product
from ..catalog.service import CatalogService
from ..core.errors import DomainError, ValidationError
from ..finance.service import ExpenseService
from ..inventory.models import StockLevel
from ..inventory.service import InventoryService
from .fields import FIELDS, Spec
from .text import normalize, similarity

MAX_ROWS = 20_000
_INVALID = object()


def read_sheet(content: bytes, filename: str) -> tuple[str, list[str], list[list[Any]]]:
    """The first sheet with data: its name, the header row and the rows under it."""
    rows: list[list[Any]] = []
    sheet_name = ""
    try:
        if filename.lower().endswith(".csv"):
            text = content.decode("utf-8-sig")
            rows = [list(r) for r in csv.reader(io.StringIO(text))]
            sheet_name = filename
        else:
            book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            for sheet in book.worksheets:
                values = [list(r) for r in sheet.iter_rows(values_only=True)]
                values = [r for r in values if any(v not in (None, "") for v in r)]
                if values:
                    rows, sheet_name = values, sheet.title
                    break
    except Exception as exc:  # openpyxl raises many kinds for a file that is not a workbook
        raise ValidationError("the file is not a readable .xlsx or .csv") from exc
    if not rows:
        return sheet_name, [], []
    header, *body = rows
    if len(body) > MAX_ROWS:
        raise ValidationError(f"a file can hold up to {MAX_ROWS} rows")
    return sheet_name, [str(h or "").strip() for h in header], body


def guess_mapping(specs: tuple[Spec, ...], headers: list[str]) -> dict[str, int]:
    normalized = [normalize(h) for h in headers]
    used: set[int] = set()
    mapping: dict[str, int] = {}
    for spec in specs:
        best, best_score = -1, 0.0
        for index, header in enumerate(normalized):
            if index in used or not header:
                continue
            for synonym in spec.synonyms:
                s = normalize(synonym)
                score = 1.0 if header == s else max(similarity(s, header), similarity(header, s)) * 0.95
                if score > best_score:
                    best, best_score = index, score
        mapping[spec.key] = best if best_score >= 0.78 else -1
        if mapping[spec.key] >= 0:
            used.add(best)
    return mapping


def _number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    cleaned = re.sub(r"[^\d.\-]", "", normalize(str(value)))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


def _parse(spec: Spec, value: Any) -> Any:
    if value is None or value == "":
        return None
    if spec.type == "text":
        text = str(value).strip()
        if isinstance(value, float) and value.is_integer():
            text = str(int(value))
        return text or None
    if spec.type == "number":
        number = _number(value)
        return _INVALID if number is None else number
    if spec.type == "money":
        number = _number(value)
        return _INVALID if number is None or number < 0 else round(number * 100)
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=zone())
    if isinstance(value, date):
        return datetime.combine(value, time(12), tzinfo=zone())
    text = str(value).strip()
    for pattern, order in ((r"^(\d{4})-(\d{1,2})-(\d{1,2})", "ymd"), (r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", "dmy")):
        match = re.match(pattern, text)
        if match:
            a, b, c = (int(x) for x in match.groups())
            y, m, d = (a, b, c) if order == "ymd" else (c, b, a)
            try:
                return datetime(y, m, d, 12, tzinfo=zone())
            except ValueError:
                return _INVALID
    return _INVALID


def parse_rows(specs, raw, mapping) -> tuple[list[tuple[int, dict]], list[dict]]:
    rows: list[tuple[int, dict]] = []
    errors: list[dict] = []
    for i, values in enumerate(raw):
        line = i + 2
        row: dict[str, Any] = {}
        bad = None
        for spec in specs:
            index = mapping.get(spec.key, -1)
            if index < 0 or index >= len(values):
                continue
            parsed = _parse(spec, values[index])
            if parsed is _INVALID:
                bad = f'{spec.key}: "{values[index]}" is not valid'
                break
            if parsed is not None:
                row[spec.key] = parsed
        if bad is None:
            for spec in specs:
                if spec.required and spec.key not in row and not any(k in row for k in spec.alternatives):
                    bad = f"{spec.key} is empty"
                    break
        if bad:
            errors.append({"row": line, "message": bad})
        else:
            rows.append((line, row))
    return rows, errors


def _json_value(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


class ImportService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def specs(self, kind: str) -> tuple[Spec, ...]:
        specs = FIELDS.get(kind)
        if specs is None:
            raise ValidationError(f"unknown import kind {kind}")
        return specs

    def preview(self, kind: str, content: bytes, filename: str) -> dict:
        specs = self.specs(kind)
        sheet, headers, raw = read_sheet(content, filename)
        if not headers:
            raise ValidationError("the first sheet has no header row")
        mapping = guess_mapping(specs, headers)
        rows, errors = parse_rows(specs, raw, mapping)
        return {
            "kind": kind,
            "sheet": sheet,
            "headers": headers,
            "mapping": mapping,
            "rows": [{k: _json_value(v) for k, v in row.items()} for _, row in rows[:50]],
            "totalRows": len(raw),
            "errors": errors[:100],
            "token": "",
        }

    def commit(
        self, kind: str, content: bytes, filename: str, mapping: dict[str, int], location_id: int, actor: str
    ) -> dict:
        specs = self.specs(kind)
        for spec in specs:
            if spec.required and mapping.get(spec.key, -1) < 0 and not any(mapping.get(k, -1) >= 0 for k in spec.alternatives):
                raise ValidationError(f"the column for {spec.key} is missing")
        CatalogService(self.session).require_location(location_id)
        _, _, raw = read_sheet(content, filename)
        rows, errors = parse_rows(specs, raw, mapping)
        result = {"created": 0, "updated": 0, "skipped": len(errors), "errors": errors}
        batch = uuid.uuid4().hex
        handler = getattr(self, f"_import_{kind}")
        handler(rows, result, location_id, actor, batch)
        result["errors"] = result["errors"][:100]
        return result

    def template(self, kind: str) -> bytes:
        specs = self.specs(kind)
        book = Workbook()
        sheet = book.active
        sheet.title = kind
        sheet.append([s.example_header for s in specs])
        sheet.append([s.example_value for s in specs])
        out = io.BytesIO()
        book.save(out)
        return out.getvalue()

    # ---- per kind ----

    def _find(self, row: dict) -> Product | None:
        code = str(row.get("sku") or row.get("barcode") or "").strip()
        if code:
            product = self.session.scalar(select(Product).where((Product.sku == code.upper()) | (Product.barcode == code)))
            if product:
                return product
        name = str(row.get("name") or "").strip()
        if name:
            return self.session.scalar(select(Product).where(func.lower(Product.name) == name.lower()))
        return None

    def _set_stock(self, product_id: int, location_id: int, target: int, actor: str, reference: str) -> None:
        current = self.session.scalar(
            select(StockLevel.quantity).where(StockLevel.location_id == location_id, StockLevel.product_id == product_id)
        ) or 0
        if target != current:
            InventoryService(self.session).adjust(
                location_id, product_id, target - current, "imported from Excel", actor, client_reference=reference
            )

    def _import_products(self, rows, result, location_id, actor, batch) -> None:
        catalog = CatalogService(self.session)
        for line, row in rows:
            sku = str(row["sku"]).strip().upper()[:64]
            existing = catalog.repo.product_by_sku(sku)
            try:
                with self.session.begin_nested():
                    if existing:
                        changes = {"name": row["name"][:200], "price_minor": row["price"]}
                        for key, column in (("category", "category"), ("unit", "unit"), ("cost", "cost_minor"), ("barcode", "barcode")):
                            if key in row:
                                changes[column] = row[key] if key != "category" else str(row[key])[:100]
                        product = catalog.update_product(existing.id, changes, actor)
                        result["updated"] += 1
                    else:
                        product = catalog.create_product(
                            sku, row["name"][:200], str(row.get("unit") or "unit")[:16], row["price"],
                            row.get("barcode"), row.get("cost", 0), str(row.get("category") or "")[:100],
                        )
                        result["created"] += 1
                    if "stock" in row:
                        self._set_stock(product.id, location_id, round(row["stock"]), actor, f"imp-{batch[:20]}-{line}")
            except (DomainError, IntegrityError, ValueError) as exc:  # one bad row must not stop the rest
                result["skipped"] += 1
                result["errors"].append({"row": line, "message": getattr(exc, "message", str(exc))})

    def _import_stock(self, rows, result, location_id, actor, batch) -> None:
        for line, row in rows:
            product = self._find(row)
            if product is None:
                result["skipped"] += 1
                result["errors"].append({"row": line, "message": "product not found"})
                continue
            self._set_stock(product.id, location_id, max(round(row["qty"]), 0), actor, f"imp-{batch[:20]}-{line}")
            result["updated"] += 1

    def _import_sales(self, rows, result, location_id, actor, batch) -> None:
        for line, row in rows:
            product = self._find(row)
            quantity = round(row["qty"])
            if product is None or quantity <= 0:
                result["skipped"] += 1
                result["errors"].append({"row": line, "message": "product not found" if product is None else "quantity must be above zero"})
                continue
            total = row.get("total")
            if total is None:
                total = round((row.get("unit_price") or product.price_minor) * quantity)
            payment = "card" if re.search(r"card|visa|فيزا|كارت|بطاق", str(row.get("payment", "")), re.IGNORECASE) else "cash"
            self.session.add(
                ImportedSale(
                    batch=batch,
                    location_id=location_id,
                    product_id=product.id,
                    sold_at=row["date"],
                    reference=str(row["ref"])[:64] if row.get("ref") else None,
                    quantity=quantity,
                    total_minor=total,
                    payment=payment,
                    created_by=actor,
                )
            )
            result["created"] += 1
        self.session.flush()

    def _import_expenses(self, rows, result, location_id, actor, batch) -> None:
        expenses = ExpenseService(self.session)
        for _, row in rows:
            expenses.create(location_id, row["category"][:100], row["amount"], row.get("note"), actor, row["date"])
            result["created"] += 1
