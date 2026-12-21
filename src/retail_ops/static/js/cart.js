import { toAsciiDigits } from "./text.js";

const MAX_QUANTITY = 10000;

export function emptyCart() {
  return { lines: [] };
}

export function isCartEmpty(cart) {
  return cart.lines.length === 0;
}

export function addToCart(cart, product, quantity = 1) {
  const line = cart.lines.find((entry) => entry.product_id === product.id);
  if (line) {
    return setQuantity(cart, product.id, line.quantity + quantity);
  }
  const added = {
    product_id: product.id,
    sku: product.sku,
    name: product.name,
    unit_price_minor: product.price_minor,
    quantity,
  };
  return { lines: [...cart.lines, added] };
}

export function setQuantity(cart, productId, quantity) {
  const capped = Math.min(quantity, MAX_QUANTITY);
  return {
    lines: cart.lines
      .map((line) => (line.product_id === productId ? { ...line, quantity: capped } : line))
      .filter((line) => line.quantity > 0),
  };
}

// prices can change while the basket is open
export function repriceCart(cart, products) {
  const byId = new Map(products.map((product) => [product.id, product]));
  return {
    lines: cart.lines.map((line) => {
      const product = byId.get(line.product_id);
      return product ? { ...line, name: product.name, unit_price_minor: product.price_minor } : line;
    }),
  };
}

export function lineTotal(line) {
  return line.unit_price_minor * line.quantity;
}

export function cartTotals(cart) {
  return {
    lineCount: cart.lines.length,
    count: cart.lines.reduce((sum, line) => sum + line.quantity, 0),
    totalMinor: cart.lines.reduce((sum, line) => sum + lineTotal(line), 0),
  };
}

export function toSaleLines(cart) {
  return cart.lines.map((line) => ({ product_id: line.product_id, quantity: line.quantity }));
}

export function parseQuantity(input) {
  const text = toAsciiDigits(input).trim();
  return /^\d{1,5}$/.test(text) ? Number(text) : null;
}
