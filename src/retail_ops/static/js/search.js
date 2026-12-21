import { foldArabic, toAsciiDigits } from "./text.js";

const LIMIT = 8;

export function isBarcode(text) {
  return /^[0-9A-Za-z-]{4,64}$/.test(text) && /\d/.test(text);
}

export function findExact(products, text) {
  const code = text.toUpperCase();
  return products.find(
    (product) =>
      product.is_active && (product.sku.toUpperCase() === code || product.barcode === text),
  );
}

function rank(product, name, code) {
  const sku = product.sku.toUpperCase();
  const title = foldArabic(product.name);
  return [
    sku === code,
    sku.startsWith(code),
    title.startsWith(name),
    title.includes(name),
    code.length > 2 && sku.includes(code),
  ].indexOf(true);
}

export function searchProducts(products, text) {
  const name = foldArabic(text);
  const code = toAsciiDigits(text).trim().toUpperCase();
  if (!name) {
    return [];
  }
  return products
    .filter((product) => product.is_active)
    .map((product) => ({ product, score: rank(product, name, code) }))
    .filter((entry) => entry.score >= 0)
    .sort((a, b) => a.score - b.score || a.product.name.localeCompare(b.product.name, "ar"))
    .slice(0, LIMIT)
    .map((entry) => entry.product);
}
