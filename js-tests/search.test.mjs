import assert from "node:assert/strict";
import test from "node:test";

import { findExact, isBarcode, searchProducts } from "../src/retail_ops/static/js/search.js";

const product = (id, sku, name, barcode = null, is_active = true) => ({ id, sku, name, barcode, is_active });
const products = [
  product(1, "RCE-5", "أرز مصري", "622100000007"),
  product(2, "SUG-1", "سكر"),
  product(3, "OLD-1", "أرز قديم", "622100000008", false),
];

test("exact code or barcode", () => {
  assert.equal(findExact(products, "rce-5").id, 1);
  assert.equal(findExact(products, "622100000007").id, 1);
  assert.equal(findExact(products, "622100000008"), undefined);
});

test("names match without hamza and skip inactive items", () => {
  assert.deepEqual(searchProducts(products, "ارز").map((row) => row.id), [1]);
  assert.deepEqual(searchProducts(products, ""), []);
});

test("what goes to the barcode endpoint", () => {
  assert.ok(isBarcode("622100000007"));
  assert.ok(!isBarcode("سكر"));
  assert.ok(!isBarcode("sugar"));
});
