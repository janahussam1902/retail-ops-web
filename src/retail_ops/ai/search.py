from ..catalog.models import Product
from ..imports.text import normalize, similarity


def rank_products(products: list[Product], query: str, limit: int = 50) -> list[Product]:
    """Exact codes first, then names that contain the words, then close spellings."""
    q = normalize(query)
    if not q:
        return products[:limit]
    scored: list[tuple[float, Product]] = []
    for product in products:
        if query.strip() in (product.barcode or "", product.sku) or query.strip().upper() == product.sku:
            score = 3.0
        else:
            name = normalize(product.name)
            if q in name:
                score = 2 + len(q) / max(len(name), 1)
            else:
                score = max(similarity(q, name), similarity(q, normalize(product.category)) * 0.6)
                if score < 0.55:
                    continue
        scored.append((score, product))
    scored.sort(key=lambda pair: -pair[0])
    return [p for _, p in scored[:limit]]
