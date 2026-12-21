import assert from "node:assert/strict";
import test from "node:test";

import { changeDue, formatMinor, parseAmount, shortfall } from "../src/retail_ops/static/js/money.js";

test("formatMinor", () => {
  assert.equal(formatMinor(0), "0.00");
  assert.equal(formatMinor(5), "0.05");
  assert.equal(formatMinor(123456789), "1,234,567.89");
  assert.equal(formatMinor(-250), "-2.50");
});

test("amounts in both digit sets", () => {
  for (const [typed, minor] of [
    ["12", 1200],
    ["12.5", 1250],
    [" 1,200.75 ", 120075],
    ["١٢", 1200],
    ["١٢٫٥", 1250],
    ["١٬٢٠٠٫٥٠", 120050],
  ]) {
    assert.equal(parseAmount(typed), minor, typed);
  }
});

test("bad amounts are refused", () => {
  for (const bad of ["", ".", "abc", "12.505", "12,5", "1,20", "-5", null]) {
    assert.equal(parseAmount(bad), null, String(bad));
  }
});

test("change and shortfall", () => {
  assert.equal(changeDue(2000, 1250), 750);
  assert.equal(changeDue(1000, 1250), 0);
  assert.equal(shortfall(1000, 1250), 250);
  assert.equal(shortfall(2000, 1250), 0);
});
