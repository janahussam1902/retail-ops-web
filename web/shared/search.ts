import type { Product } from "./types";
import { normalize, similarity } from "./text";

/** Typo-tolerant ranking: exact codes first, then substring, then fuzzy similarity. */
export function rankProducts(products: Product[], query: string, limit = 50): Product[] {
  const q = normalize(query);
  if (!q) return products.slice(0, limit);
  const scored: { product: Product; score: number }[] = [];
  for (const product of products) {
    let score = 0;
    if (product.barcode === query.trim() || product.sku.toLowerCase() === query.trim().toLowerCase()) score = 3;
    else {
      const name = normalize(product.name);
      if (name.includes(q)) score = 2 + q.length / Math.max(name.length, 1);
      else {
        const s = Math.max(similarity(q, name), similarity(q, normalize(product.category)) * 0.6);
        if (s >= 0.55) score = s;
      }
    }
    if (score > 0) scored.push({ product, score });
  }
  return scored
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((s) => s.product);
}
