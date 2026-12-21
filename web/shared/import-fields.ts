import type { ImportKind } from "./types";

export interface FieldSpec {
  key: string;
  type: "text" | "number" | "money" | "date";
  required?: boolean;
  /** another field that can stand in for this one */
  alternatives?: string[];
  synonyms: string[];
  example: { header: string; value: string | number };
}

const SKU: FieldSpec = {
  key: "sku",
  type: "text",
  required: true,
  alternatives: ["barcode", "name"],
  synonyms: ["sku", "code", "item code", "product code", "كود", "الكود", "كود الصنف", "رقم الصنف", "كود المنتج"],
  example: { header: "SKU", value: "WTR-15" },
};
const BARCODE: FieldSpec = {
  key: "barcode",
  type: "text",
  synonyms: ["barcode", "ean", "upc", "باركود", "الباركود"],
  example: { header: "Barcode", value: "6223000000017" },
};
const NAME: FieldSpec = {
  key: "name",
  type: "text",
  synonyms: ["name", "product", "item", "product name", "item name", "description", "اسم", "الاسم", "اسم الصنف", "الصنف", "المنتج", "اسم المنتج"],
  example: { header: "Name", value: "Water 1.5 L" },
};
const DATE: FieldSpec = {
  key: "date",
  type: "date",
  required: true,
  synonyms: ["date", "day", "invoice date", "تاريخ", "التاريخ", "اليوم", "تاريخ الفاتورة"],
  example: { header: "Date", value: "2026-12-01" },
};
const QTY: FieldSpec = {
  key: "qty",
  type: "number",
  required: true,
  synonyms: ["qty", "quantity", "count", "units", "كمية", "الكمية", "العدد"],
  example: { header: "Qty", value: 3 },
};
const REF: FieldSpec = {
  key: "ref",
  type: "text",
  synonyms: ["invoice", "invoice no", "receipt", "ref", "reference", "order", "رقم الفاتورة", "الفاتورة", "فاتورة", "رقم الايصال"],
  example: { header: "Invoice", value: "INV-1001" },
};

export const FIELDS: Record<ImportKind, FieldSpec[]> = {
  products: [
    { ...SKU, alternatives: undefined },
    { ...NAME, required: true },
    BARCODE,
    {
      key: "category",
      type: "text",
      synonyms: ["category", "group", "department", "قسم", "القسم", "الفئة", "المجموعة", "التصنيف"],
      example: { header: "Category", value: "Beverages" },
    },
    { key: "unit", type: "text", synonyms: ["unit", "uom", "وحدة", "الوحدة"], example: { header: "Unit", value: "unit" } },
    {
      key: "price",
      type: "money",
      required: true,
      synonyms: ["price", "sale price", "selling price", "retail price", "سعر", "السعر", "سعر البيع"],
      example: { header: "Price", value: 7.5 },
    },
    {
      key: "cost",
      type: "money",
      synonyms: ["cost", "cost price", "purchase price", "تكلفة", "التكلفة", "سعر الشراء", "سعر التكلفة"],
      example: { header: "Cost", value: 5.25 },
    },
    {
      key: "min_stock",
      type: "number",
      synonyms: ["min stock", "minimum", "reorder level", "reorder point", "حد الطلب", "الحد الادني"],
      example: { header: "Min stock", value: 24 },
    },
    {
      key: "stock",
      type: "number",
      synonyms: ["stock", "on hand", "balance", "رصيد", "الرصيد", "المخزون", "الكمية المتاحة"],
      example: { header: "Stock", value: 120 },
    },
  ],
  stock: [SKU, BARCODE, NAME, { ...QTY, synonyms: [...QTY.synonyms, "stock", "counted", "رصيد", "الرصيد", "الجرد"] }],
  sales: [
    DATE,
    REF,
    SKU,
    BARCODE,
    NAME,
    QTY,
    {
      key: "unit_price",
      type: "money",
      synonyms: ["price", "unit price", "سعر", "السعر", "سعر الوحدة"],
      example: { header: "Unit price", value: 7.5 },
    },
    {
      key: "total",
      type: "money",
      synonyms: ["total", "amount", "line total", "value", "الاجمالي", "اجمالي", "القيمة", "المبلغ"],
      example: { header: "Total", value: 22.5 },
    },
    {
      key: "payment",
      type: "text",
      synonyms: ["payment", "payment method", "method", "طريقة الدفع", "الدفع"],
      example: { header: "Payment", value: "cash" },
    },
  ],
  purchases: [
    { ...DATE, required: false },
    REF,
    {
      key: "supplier",
      type: "text",
      synonyms: ["supplier", "vendor", "مورد", "المورد"],
      example: { header: "Supplier", value: "Nile Foods" },
    },
    SKU,
    BARCODE,
    NAME,
    QTY,
    {
      key: "unit_cost",
      type: "money",
      synonyms: ["cost", "unit cost", "price", "تكلفة", "سعر الشراء", "السعر"],
      example: { header: "Unit cost", value: 5.25 },
    },
  ],
  expenses: [
    DATE,
    {
      key: "category",
      type: "text",
      required: true,
      synonyms: ["category", "type", "expense", "بند", "البند", "نوع المصروف", "المصروف"],
      example: { header: "Category", value: "Rent" },
    },
    {
      key: "amount",
      type: "money",
      required: true,
      synonyms: ["amount", "value", "total", "المبلغ", "القيمة"],
      example: { header: "Amount", value: 8000 },
    },
    { key: "note", type: "text", synonyms: ["note", "notes", "description", "ملاحظة", "ملاحظات", "بيان"], example: { header: "Note", value: "December" } },
  ],
};
