import assert from "node:assert/strict";
import test from "node:test";

import {
  cardPayment,
  isUncertain,
  newReference,
  sameLines,
  saleRequest,
  saleTax,
  withUnitsLeft,
} from "../src/retail_ops/static/js/sale.js";
import { mergeNewest } from "../src/retail_ops/static/js/sales-list.js";

test("a sale always carries its reference", () => {
  const cart = { lines: [{ product_id: 1, quantity: 2, name: "Water", unit_price_minor: 500 }] };
  const payment = { method: "cash", amount_minor: 1000 };
  assert.deepEqual(saleRequest({ shiftId: 4, reference: "r1", cart, payment }), {
    shift_id: 4,
    client_reference: "r1",
    lines: [{ product_id: 1, quantity: 2 }],
    payments: [payment],
  });
  assert.match(newReference(), /^[0-9a-f]{32}$/);
  assert.notEqual(newReference(), newReference());
});

test("card terminal reference", () => {
  assert.equal(cardPayment(500, " T-1 ").terminal_reference, "T-1");
  assert.ok(!("terminal_reference" in cardPayment(500, " ")));
});

test("only a clear refusal ends a sale", () => {
  for (const status of [0, 401, 403, 429, 500, 503]) {
    assert.ok(isUncertain({ status }), status);
  }
  for (const status of [404, 409, 422]) {
    assert.ok(!isUncertain({ status }), status);
  }
});

test("VAT comes from the sale lines", () => {
  const line = (net_minor, tax_minor, rate_bp) => ({ net_minor, tax_minor, rate_bp });
  assert.deepEqual(saleTax({ lines: [line(439, 61, 1400), line(877, 123, 1400)] }), {
    netMinor: 1316,
    taxMinor: 184,
    rate: 14,
  });
  assert.equal(saleTax({ lines: [line(439, 61, 1400), line(500, 0, 0)] }).rate, null);
  assert.equal(saleTax({ lines: [line(439, 61, 1400), line(null, null, null)] }), null);
});

test("units left after returns", () => {
  const sale = { lines: [{ id: 1, quantity: 3 }, { id: 2, quantity: 1 }] };
  const returns = [
    { lines: [{ sale_line_id: 1, quantity: 1 }] },
    { lines: [{ sale_line_id: 1, quantity: 1 }] },
  ];
  assert.deepEqual(withUnitsLeft(sale, returns).map((line) => line.left), [1, 1]);
});

test("an edited cart differs from the saved sale", () => {
  const saved = [{ product_id: 1, quantity: 1 }, { product_id: 2, quantity: 2 }];
  assert.ok(sameLines(saved, { lines: [...saved].reverse() }));
  assert.ok(!sameLines(saved, { lines: [saved[0]] }));
});

test("a refreshed page does not repeat sales", () => {
  const rows = mergeNewest([{ id: 4 }, { id: 3 }], [{ id: 5 }, { id: 4, voided: true }]);
  assert.deepEqual(rows, [{ id: 5 }, { id: 4, voided: true }, { id: 3 }]);
  assert.deepEqual(mergeNewest([{ id: 1 }], [{ id: 9 }]), [{ id: 9 }]);
});
