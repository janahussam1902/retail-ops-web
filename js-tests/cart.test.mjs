import assert from "node:assert/strict";
import test from "node:test";

import {
  addToCart,
  cartTotals,
  emptyCart,
  isCartEmpty,
  parseQuantity,
  repriceCart,
  setQuantity,
  toSaleLines,
} from "../src/retail_ops/static/js/cart.js";

const water = { id: 1, sku: "WTR-15", name: "Water", price_minor: 500 };
const sugar = { id: 2, sku: "SUG-1", name: "Sugar", price_minor: 4250 };

test("the same item keeps one line", () => {
  const cart = addToCart(addToCart(emptyCart(), water), water, 2);
  assert.deepEqual(toSaleLines(cart), [{ product_id: 1, quantity: 3 }]);
});

test("zero removes the line and big numbers are capped", () => {
  const cart = addToCart(emptyCart(), water);
  assert.ok(isCartEmpty(setQuantity(cart, 1, 0)));
  assert.equal(setQuantity(cart, 1, 99999).lines[0].quantity, 10000);
});

test("totals", () => {
  const cart = addToCart(addToCart(emptyCart(), water, 3), sugar);
  assert.deepEqual(cartTotals(cart), { lineCount: 2, count: 4, totalMinor: 5750 });
  assert.equal(cartTotals(emptyCart()).totalMinor, 0);
});

test("a new price reaches the open cart", () => {
  const cart = repriceCart(addToCart(emptyCart(), water), [{ ...water, price_minor: 600 }]);
  assert.equal(cartTotals(cart).totalMinor, 600);
});

test("quantities are whole numbers", () => {
  assert.equal(parseQuantity("٣"), 3);
  for (const bad of ["", "1.5", "-1", "abc"]) {
    assert.equal(parseQuantity(bad), null);
  }
});
