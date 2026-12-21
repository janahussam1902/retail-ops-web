// taking the payment, retrying it and the finished sale
import { cartTotals, isCartEmpty } from "./cart.js";
import {
  clearCart,
  focusSearch,
  loadCatalogue,
  refreshCatalogue,
  saveCart,
  takeFromStock,
  wireCatalogue,
} from "./catalogue.js";
import { showOpenShift } from "./drawer.js";
import { makeFailure } from "./errors.js";
import { amountHtml, changeDue, formatMinor, parseAmount, shortfall } from "./money.js";
import {
  cardPayment,
  isUncertain,
  newReference,
  paymentText,
  sameLines,
  saleRequest,
  saleTax,
} from "./sale.js";
import { bi } from "./text.js";
import { api, askSignIn, failureOrSignIn, goTo, persist, state } from "./till-state.js";
import { el, failureOf, printReceipt, showFailure, showNotice, whileBusy } from "./ui.js";

const screen = { pay: null, busy: false, total: 0, sale: null, printed: false };

// payment

function render() {
  const totals = cartTotals(state.cart);
  const empty = isCartEmpty(state.cart);
  el("totals").innerHTML = `<div class="total-hero">${bi("الإجمالي", "Total")}
      <span class="total-value">${amountHtml(totals.totalMinor)}</span></div>
    <p class="total-count">${bi(`الأصناف ${totals.lineCount} · القطع ${totals.count}`, `${totals.lineCount} lines · ${totals.count} units`)}</p>`;
  el("payIdle").hidden = Boolean(screen.pay) || screen.busy;
  el("payCashPanel").hidden = screen.pay !== "cash" || screen.busy;
  el("payCardPanel").hidden = screen.pay !== "card" || screen.busy;
  el("payBusy").hidden = !screen.busy;
  el("payCash").disabled = empty;
  el("payCard").disabled = empty;
  renderChange();
}

// a new total needs the payment taken again
function cartChanged(edited) {
  const total = cartTotals(state.cart).totalMinor;
  if (total !== screen.total && !screen.busy) {
    screen.pay = null;
  }
  screen.total = total;
  if (edited) {
    showFailure(el("saleError"), null);
  }
  render();
}

function renderChange() {
  const total = cartTotals(state.cart).totalMinor;
  const tendered = parseAmount(el("tenderedInput").value);
  const missing = tendered === null ? 0 : shortfall(tendered, total);
  el("changeBox").classList.toggle("short", missing > 0);
  let value = amountHtml(changeDue(tendered ?? 0, total));
  if (tendered === null) {
    value = `<span class="footnote">${bi("اكتب المبلغ المستلم", "Enter the amount received")}</span>`;
  } else if (missing) {
    value = `<span class="badge danger">${bi(`ناقص ${formatMinor(missing)}`, `Short ${formatMinor(missing)}`)}</span>`;
  }
  el("changeValue").innerHTML = value;
}

export function startPayment(method) {
  if (state.view !== "sell" || isCartEmpty(state.cart) || screen.busy) {
    return;
  }
  screen.pay = method;
  showFailure(el("saleError"), null);
  el("tenderedInput").value = formatMinor(cartTotals(state.cart).totalMinor);
  el("terminalInput").value = "";
  render();
  const input = el(method === "cash" ? "tenderedInput" : "terminalInput");
  input.focus();
  input.select();
}

function cancelPayment() {
  screen.pay = null;
  render();
  focusSearch();
}

function confirmPayment(event) {
  event.preventDefault();
  const total = cartTotals(state.cart).totalMinor;
  if (screen.pay === "card") {
    sell(cardPayment(total, el("terminalInput").value));
    return;
  }
  const tendered = parseAmount(el("tenderedInput").value);
  if (tendered === null || tendered < total) {
    el("tenderedInput").focus();
    return;
  }
  sell({ method: "cash", amount_minor: tendered });
}

function sell(payment) {
  if (screen.busy) {
    return;
  }
  // one reference per basket, so no retry can sell it twice
  state.reference ??= newReference();
  state.pending = saleRequest({
    shiftId: state.shift.id,
    reference: state.reference,
    cart: state.cart,
    payment,
  });
  persist();
  sendPending();
}

async function sendPending() {
  screen.busy = true;
  render();
  try {
    adopt(await api.createSale(state.pending));
  } catch (error) {
    await saleFailed(error);
  } finally {
    screen.busy = false;
    screen.pay = null;
    render();
  }
}

async function saleFailed(error) {
  if (error.status === 401) {
    askSignIn();
    return;
  }
  const failure = failureOf(error);
  if (isUncertain(error)) {
    showUnconfirmed(failure);
    return;
  }
  if (failure.key === "used_reference") {
    await checkPending();
    return;
  }
  state.pending = null;
  persist();
  if (failure.key === "shift_closed") {
    state.shift = null;
    await showOpenShift();
    showFailure(el("openShiftError"), failure);
    return;
  }
  goTo("sell");
  showFailure(el("saleError"), failure);
  loadCatalogue();
}

// a sale with no answer

function showUnconfirmed(failure = null) {
  const paid = amountHtml(state.pending.payments[0].amount_minor);
  el("unconfirmedDetail").innerHTML = `${bi("المبلغ المدفوع", "Amount paid")} ${paid}`;
  showFailure(el("unconfirmedError"), failure);
  goTo("unconfirmed");
}

async function checkPending() {
  let found;
  try {
    [found] = await api.sales({
      locationId: state.branchId,
      clientReference: state.pending.client_reference,
      limit: 1,
    });
  } catch (error) {
    const failure = failureOrSignIn(error);
    if (failure) {
      showUnconfirmed(failure);
    }
    return;
  }
  if (!found) {
    notSaved();
    return;
  }
  const edited = !sameLines(found.lines, state.cart);
  adopt(found);
  if (edited) {
    showNotice({
      ar: "البيعة دي اتسجلت قبل ما السلة تتعدل. أي صنف اتزاد بعدها محتاج بيعة جديدة.",
      en: "This sale was saved before the cart changed. Items added later need a new sale.",
    });
  }
}

function notSaved() {
  state.pending = null;
  persist();
  resumeSelling();
  showFailure(
    el("saleError"),
    makeFailure(
      "not_saved",
      ["البيعة ما اتسجلتش", "السلة زي ما هي، تقدر تحصّلها تاني."],
      ["The sale was not saved", "The cart is unchanged, you can take the payment again."],
    ),
  );
}

// sale done

function adopt(sale) {
  takeFromStock(sale.lines);
  state.pending = null;
  state.reference = null;
  Object.assign(screen, { sale, printed: false });
  clearCart();
  renderDone(sale);
  showNotice(null);
  goTo("done");
  el("newSale").focus();
}

function renderDone(sale) {
  const tax = saleTax(sale);
  const rate = tax?.rate ? ` ${tax.rate}%` : "";
  el("doneReference").textContent = sale.reference;
  el("doneTotal").innerHTML = amountHtml(sale.total_minor);
  el("donePaid").textContent = paymentText(sale);
  el("doneTax").hidden = !tax;
  el("doneTax").innerHTML = tax
    ? `<div><dt>${bi("قبل الضريبة", "Before VAT")}</dt><dd>${amountHtml(tax.netMinor)}</dd></div>
      <div><dt>${bi(`ض.ق.م${rate}`, `VAT${rate}`)}</dt><dd>${amountHtml(tax.taxMinor)}</dd></div>`
    : "";
  el("doneChange").hidden = !sale.change_minor;
  el("doneChange").innerHTML = `${bi("الباقي", "Change")}
    <span class="change-value">${amountHtml(sale.change_minor)}</span>`;
  showFailure(el("doneError"), null);
}

async function printLast() {
  try {
    await printReceipt(api, screen.sale.id, screen.printed);
    screen.printed = true;
  } catch (error) {
    const failure = failureOrSignIn(error);
    if (failure) {
      showFailure(el("doneError"), failure);
    }
  }
}

// the next screen after a sign-in, a sale or a finished check
export function resumeSelling() {
  if (state.pending) {
    showUnconfirmed();
  } else if (state.shift) {
    goTo("sell");
    saveCart(state.cart);
    focusSearch();
    refreshCatalogue();
  } else {
    showOpenShift();
  }
}

export function wireSell() {
  wireCatalogue(cartChanged);
  el("payCash").addEventListener("click", () => startPayment("cash"));
  el("payCard").addEventListener("click", () => startPayment("card"));
  el("tenderedInput").addEventListener("input", renderChange);
  el("quickCash").addEventListener("click", (event) => {
    const button = event.target.closest("[data-cash]");
    if (button) {
      el("tenderedInput").value = formatMinor(Number(button.dataset.cash));
      renderChange();
    }
  });
  for (const id of ["payCashPanel", "payCardPanel"]) {
    el(id).addEventListener("submit", confirmPayment);
    el(id).addEventListener("keydown", (event) => event.key === "Escape" && cancelPayment());
    el(id).querySelector("[data-back]").addEventListener("click", cancelPayment);
  }
  el("checkSale").addEventListener("click", () => whileBusy(el("checkSale"), checkPending));
  el("retrySale").addEventListener("click", () => whileBusy(el("retrySale"), sendPending));
  el("newSale").addEventListener("click", resumeSelling);
  el("printReceipt").addEventListener("click", () => whileBusy(el("printReceipt"), printLast));
}
