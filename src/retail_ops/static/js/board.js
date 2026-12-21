const SEVERITY_RANK = { danger: 0, warn: 1 };
const BIG_VARIANCE = 5000;

export function classifyStock(quantity, threshold) {
  if (quantity <= 0) {
    return "out";
  }
  return quantity <= threshold ? "low" : "ok";
}

// newest first, each row once
export function mergeById(...lists) {
  const rows = new Map(lists.flat().map((row) => [row.id, row]));
  return [...rows.values()].sort((a, b) => b.id - a.id);
}

// a product never received at a branch has no stock row, it is shown as zero
export function fillMissingStock(stockRows, branches, products) {
  const seen = new Set(stockRows.map((row) => `${row.location_id}:${row.product_id}`));
  const missing = branches.flatMap((location) =>
    products
      .filter((product) => !seen.has(`${location.id}:${product.id}`))
      .map((product) => ({
        location_id: location.id,
        location_code: location.code,
        product_id: product.id,
        sku: product.sku,
        quantity: 0,
        neverReceived: true,
      })),
  );
  return [...stockRows, ...missing];
}

// the marks keep the arrow pointing at the destination between two latin codes
export function routeText(transfer) {
  return `${transfer.from_location_code} \u200f←\u200f ${transfer.to_location_code}`;
}

function shiftItem(shift) {
  return {
    severity: Math.abs(shift.variance_minor) >= BIG_VARIANCE ? "danger" : "warn",
    whatAr: `وردية #${shift.id} قفلت بفرق`,
    whatEn: `Shift #${shift.id} closed with a variance`,
    why: `${shift.cashier_email.split("@")[0]} · ${(shift.variance_minor / 100).toFixed(2)}`,
  };
}

const TRANSFER_TEXT = {
  ready: ["جاهز للصرف", "is ready to dispatch"],
  in_transit: ["في الطريق ومستني استلام", "is in transit and not received"],
};

function transferItem(transfer) {
  const [ar, en] = TRANSFER_TEXT[transfer.status];
  return {
    severity: "warn",
    transferId: transfer.id,
    whatAr: `تحويل ${transfer.reference} ${ar}`,
    whatEn: `Transfer ${transfer.reference} ${en}`,
    why: routeText(transfer),
  };
}

function stockItem(row, productName) {
  const out = row.quantity <= 0;
  return {
    severity: out ? "danger" : "warn",
    whatAr: `${productName(row.product_id)} ${out ? "نفد" : "قرب يخلص"}`,
    whatEn: `${row.sku} ${out ? "is out of stock" : "is running low"}`,
    why: `${row.location_code} · ${row.quantity}`,
  };
}

export function buildAttention({ shifts, transfers, stockRows, productName, threshold }) {
  return [
    ...shifts.filter((shift) => shift.variance_minor).map(shiftItem),
    ...transfers.filter((transfer) => transfer.status in TRANSFER_TEXT).map(transferItem),
    ...stockRows
      .filter((row) => !row.neverReceived && classifyStock(row.quantity, threshold) !== "ok")
      .map((row) => stockItem(row, productName)),
  ].sort((a, b) => SEVERITY_RANK[a.severity] - SEVERITY_RANK[b.severity]);
}
