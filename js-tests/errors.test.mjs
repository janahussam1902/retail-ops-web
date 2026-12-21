import assert from "node:assert/strict";
import test from "node:test";

import { describeFailure, describeLoginFailure } from "../src/retail_ops/static/js/errors.js";

const refused = (status, message) => describeFailure({ status, payload: { error: "x", message } });

test("known refusals", () => {
  const cases = [
    ["location 3 holds 4 units of product 7, 5 are needed", "insufficient_stock"],
    ["payments cover 450 of 500 minor units", "underpaid"],
    ["product WTR-15 has no price", "no_price"],
    ["shift 4 is closed", "shift_closed"],
    ["client_reference s1 was used for another sale", "used_reference"],
  ];
  for (const [message, key] of cases) {
    assert.equal(refused(409, message).key, key);
  }
  assert.match(refused(409, cases[0][0]).bodyEn, /Available 4, needed 5/);
  assert.match(refused(422, cases[1][0]).bodyEn, /4\.50.*5\.00/);
});

test("role and session", () => {
  assert.equal(describeFailure({ status: 403 }).key, "forbidden");
  assert.equal(describeFailure({ status: 401 }).key, "unauthorized");
});

test("no answer never says saved or not saved", () => {
  for (const error of [{ status: 0 }, { status: 0, timedOut: true }, { status: 503 }]) {
    assert.match(describeFailure(error).bodyEn, /is unknown/);
  }
});

test("an unknown refusal shows the server message", () => {
  assert.equal(refused(409, "something new").detail, "something new");
});

test("wrong password", () => {
  assert.equal(describeLoginFailure({ status: 401 }).key, "credentials");
  assert.equal(describeLoginFailure({ status: 429 }).key, "too_many");
});
