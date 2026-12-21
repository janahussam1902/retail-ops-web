import assert from "node:assert/strict";
import test from "node:test";

import {
  buildAttention,
  classifyStock,
  fillMissingStock,
  mergeById,
} from "../src/retail_ops/static/js/board.js";

const attention = (input) =>
  buildAttention({
    shifts: [],
    transfers: [],
    stockRows: [],
    productName: () => "Milk",
    threshold: 10,
    ...input,
  });

const transfer = (id, status) => ({
  id,
  status,
  reference: `TR-${id}`,
  from_location_code: "WH",
  to_location_code: "B1",
});

test("stock levels", () => {
  assert.equal(classifyStock(0, 10), "out");
  assert.equal(classifyStock(10, 10), "low");
  assert.equal(classifyStock(11, 10), "ok");
});

test("shift differences", () => {
  const shift = (id, variance_minor) => ({ id, cashier_email: "nour@shop", variance_minor });
  const items = attention({ shifts: [shift(1, 0), shift(2, -1200), shift(3, 9000), shift(4, null)] });
  assert.deepEqual(items.map((item) => item.severity), ["danger", "warn"]);
  assert.match(items[1].why, /-12\.00/);
});

test("waiting transfers", () => {
  const items = attention({
    transfers: [transfer(4, "ready"), transfer(5, "in_transit"), transfer(6, "done")],
  });
  assert.deepEqual(items.map((item) => item.transferId), [4, 5]);
});

test("out of stock comes before low, never received stays out", () => {
  const row = (quantity, extra) => ({ product_id: 1, sku: "MLK", location_code: "B1", quantity, ...extra });
  const items = attention({ stockRows: [row(4), row(0), row(0, { neverReceived: true })] });
  assert.deepEqual(items.map((item) => item.severity), ["danger", "warn"]);
});

test("a missing balance is shown as zero", () => {
  const rows = fillMissingStock(
    [{ location_id: 2, product_id: 10, quantity: 6 }],
    [{ id: 2, code: "B1" }],
    [
      { id: 10, sku: "MLK" },
      { id: 11, sku: "BRD" },
    ],
  );
  assert.deepEqual(rows.map((row) => [row.product_id, row.quantity]), [[10, 6], [11, 0]]);
});

test("merged lists hold each row once, newest first", () => {
  const rows = mergeById([{ id: 1 }, { id: 3 }], [{ id: 3 }, { id: 2 }]);
  assert.deepEqual(rows.map((row) => row.id), [3, 2, 1]);
});
