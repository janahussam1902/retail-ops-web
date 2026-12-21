import { toSaleLines } from "./cart.js";

// randomUUID needs https, this works on a shop network too
export function newReference() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export function saleRequest({ shiftId, reference, cart, payment }) {
  return {
    shift_id: shiftId,
    client_reference: reference,
    lines: toSaleLines(cart),
    payments: [payment],
  };
}

export function cardPayment(amountMinor, terminalReference) {
  const payment = { method: "card", amount_minor: amountMinor };
  const reference = terminalReference.trim();
  return reference ? { ...payment, terminal_reference: reference } : payment;
}

// true when the request may have been saved although no answer came back
export function isUncertain(error) {
  return error.status === 0 || error.status >= 500 || [401, 403, 429].includes(error.status);
}

export function sameLines(saleLines, cart) {
  const key = (lines) =>
    lines
      .map((line) => `${line.product_id}:${line.quantity}`)
      .sort()
      .join();
  return key(saleLines) === key(cart.lines);
}

// null when a line has no tax profile
export function saleTax(sale) {
  if (sale.lines.some((line) => line.tax_minor === null)) {
    return null;
  }
  const rates = new Set(sale.lines.map((line) => line.rate_bp));
  return {
    netMinor: sale.lines.reduce((sum, line) => sum + line.net_minor, 0),
    taxMinor: sale.lines.reduce((sum, line) => sum + line.tax_minor, 0),
    rate: rates.size === 1 ? [...rates][0] / 100 : null,
  };
}

export function withUnitsLeft(sale, returns) {
  const returned = new Map();
  for (const line of returns.flatMap((entry) => entry.lines)) {
    returned.set(line.sale_line_id, (returned.get(line.sale_line_id) ?? 0) + line.quantity);
  }
  return sale.lines.map((line) => ({ ...line, left: line.quantity - (returned.get(line.id) ?? 0) }));
}

export function paidBy(sale, method) {
  return sale.payments
    .filter((payment) => payment.method === method)
    .reduce((sum, payment) => sum + payment.amount_minor, 0);
}

const PAID_TEXT = { cash: "كاش", card: "بطاقة" };

export function paymentText(sale) {
  return [...new Set(sale.payments.map((payment) => PAID_TEXT[payment.method]))].join(" + ");
}
