from dataclasses import dataclass, field
from typing import Literal

FieldType = Literal["text", "number", "money", "date"]


@dataclass(frozen=True)
class Spec:
    key: str
    type: FieldType
    synonyms: tuple[str, ...]
    example_header: str
    example_value: object
    required: bool = False
    alternatives: tuple[str, ...] = field(default=())


SKU = Spec(
    "sku", "text",
    ("sku", "code", "item code", "product code", "كود", "الكود", "كود الصنف", "رقم الصنف", "كود المنتج"),
    "SKU", "WTR-15", True, ("barcode", "name"),
)
BARCODE = Spec("barcode", "text", ("barcode", "ean", "upc", "باركود", "الباركود"), "Barcode", "6223000000017")
NAME = Spec(
    "name", "text",
    ("name", "product", "item", "product name", "item name", "description", "اسم", "الاسم",
     "اسم الصنف", "الصنف", "المنتج", "اسم المنتج"),
    "Name", "Water 1.5 L",
)
DATE = Spec(
    "date", "date", ("date", "day", "invoice date", "تاريخ", "التاريخ", "اليوم", "تاريخ الفاتورة"),
    "Date", "2026-12-01", True,
)
QTY = Spec("qty", "number", ("qty", "quantity", "count", "units", "كمية", "الكمية", "العدد"), "Qty", 3, True)

FIELDS: dict[str, tuple[Spec, ...]] = {
    "products": (
        Spec(SKU.key, "text", SKU.synonyms, "SKU", "WTR-15", True),
        Spec(NAME.key, "text", NAME.synonyms, "Name", "Water 1.5 L", True),
        BARCODE,
        Spec("category", "text", ("category", "group", "department", "قسم", "القسم", "الفئة", "المجموعة", "التصنيف"), "Category", "Beverages"),
        Spec("unit", "text", ("unit", "uom", "وحدة", "الوحدة"), "Unit", "unit"),
        Spec("price", "money", ("price", "sale price", "selling price", "retail price", "سعر", "السعر", "سعر البيع"), "Price", 7.5, True),
        Spec("cost", "money", ("cost", "cost price", "purchase price", "تكلفة", "التكلفة", "سعر الشراء", "سعر التكلفة"), "Cost", 5.25),
        Spec("stock", "number", ("stock", "on hand", "balance", "رصيد", "الرصيد", "المخزون", "الكمية المتاحة"), "Stock", 120),
    ),
    "stock": (
        SKU, BARCODE, NAME,
        Spec("qty", "number", (*QTY.synonyms, "stock", "counted", "رصيد", "الرصيد", "الجرد"), "Qty", 40, True),
    ),
    "sales": (
        DATE,
        Spec("ref", "text", ("invoice", "invoice no", "receipt", "ref", "reference", "order", "رقم الفاتورة", "الفاتورة", "فاتورة", "رقم الايصال"), "Invoice", "INV-1001"),
        SKU, BARCODE, NAME, QTY,
        Spec("unit_price", "money", ("price", "unit price", "سعر", "السعر", "سعر الوحدة"), "Unit price", 7.5),
        Spec("total", "money", ("total", "amount", "line total", "value", "الاجمالي", "اجمالي", "القيمة", "المبلغ"), "Total", 22.5),
        Spec("payment", "text", ("payment", "payment method", "method", "طريقة الدفع", "الدفع"), "Payment", "cash"),
    ),
    "expenses": (
        DATE,
        Spec("category", "text", ("category", "type", "expense", "بند", "البند", "نوع المصروف", "المصروف"), "Category", "Rent", True),
        Spec("amount", "money", ("amount", "value", "total", "المبلغ", "القيمة"), "Amount", 8000, True),
        Spec("note", "text", ("note", "notes", "description", "ملاحظة", "ملاحظات", "بيان"), "Note", "December"),
    ),
}
