import { parseQuantity } from "./cart.js";
import { amountHtml, formatMinor, parseAmount } from "./money.js";
import { newReference, paidBy, saleTax, withUnitsLeft } from "./sale.js";
import { bi, esc } from "./text.js";
import {
  dateTimeLabel,
  el,
  failureOf,
  printReceipt,
  shortEmail,
  showFailure,
  skeletonLines,
  whileBusy,
} from "./ui.js";

function lineHtml(line, name) {
  const returned = line.quantity - line.left;
  return `<tr>
    <td>${esc(name)}${returned ? ` <span class="badge warn">${bi(`رجع ${returned}`, `${returned} returned`)}</span>` : ""}</td>
    <td class="num">${line.quantity}</td>
    <td class="num unit-price">${formatMinor(line.unit_price_minor)}</td>
    <td class="num">${formatMinor(line.line_total_minor)}</td>
    <td class="return-only"><input class="num" type="text" inputmode="numeric" value="0" data-line="${line.id}"
      aria-label="الكمية اللي راجعة من ${esc(name)}" ${line.left ? "" : "disabled"}></td>
  </tr>`;
}

function totalsHtml(sale) {
  const tax = saleTax(sale);
  const rows = [];
  if (tax) {
    const rate = tax.rate === null ? "" : ` ${tax.rate}%`;
    rows.push([bi("قبل الضريبة", "Before VAT"), tax.netMinor]);
    rows.push([bi(`ض.ق.م${rate}`, `VAT${rate}`), tax.taxMinor]);
  }
  rows.push([bi("الإجمالي", "Total"), sale.total_minor]);
  if (sale.change_minor) {
    rows.push([bi("الباقي", "Change"), sale.change_minor]);
  }
  return rows.map(([label, minor]) => `<div><dt>${label}</dt><dd>${amountHtml(minor)}</dd></div>`).join("");
}

function paymentsHtml(sale) {
  return sale.payments
    .map((payment) => {
      const label = payment.method === "cash" ? "كاش" : "بطاقة";
      const reference = payment.terminal_reference
        ? ` <span class="mono">${esc(payment.terminal_reference)}</span>`
        : "";
      return `${label} ${formatMinor(payment.amount_minor)}${reference}`;
    })
    .join(" + ");
}

function returnsHtml(returns) {
  return returns
    .map(
      (entry) => `<li><span class="mono">${esc(entry.reference)}</span> ${amountHtml(entry.total_minor)}
        <span class="footnote">${esc(entry.reason)} · ${esc(shortEmail(entry.created_by))} · ${esc(dateTimeLabel(entry.created_at))}</span></li>`,
    )
    .join("");
}

function saleHtml({ sale, lines, returns, names }) {
  const voided = sale.voided_at
    ? `<p class="banner danger">${bi(`ملغية: ${sale.void_reason}`, `Voided by ${shortEmail(sale.voided_by)}`)}</p>`
    : "";
  return `${voided}
    <p class="footnote">${esc(dateTimeLabel(sale.created_at))} · ${esc(shortEmail(sale.cashier_email))} · ${paymentsHtml(sale)}</p>
    <div class="table-wrap"><table class="table">
      <thead><tr>
        <th>${bi("الصنف", "Item")}</th><th class="num">${bi("الكمية", "Qty")}</th>
        <th class="num unit-price">${bi("السعر", "Price")}</th><th class="num">${bi("الإجمالي", "Total")}</th>
        <th class="return-only">${bi("راجع", "Return")}</th>
      </tr></thead>
      <tbody>${lines.map((line) => lineHtml(line, names(line.product_id))).join("")}</tbody>
    </table></div>
    <dl class="total-secondary">${totalsHtml(sale)}</dl>
    ${returns.length ? `<h3>${bi("المرتجعات", "Returns")}</h3><ul class="returns">${returnsHtml(returns)}</ul>` : ""}`;
}

function shiftOptions(shifts, preferred) {
  return shifts
    .map(
      (shift) =>
        `<option value="${shift.id}" ${shift.id === preferred ? "selected" : ""}>#${shift.id} · ${esc(shortEmail(shift.cashier_email))}</option>`,
    )
    .join("");
}

// one sale with its lines, returns and receipt. Return and void are for admins
export function createSaleDialog({ api, isAdmin, shiftId, names, onChange, onSignedOut }) {
  const dialog = el("saleDialog");
  const references = new Map();
  let shown = null;
  let mode = "view";

  function fail(error) {
    if (error.status === 401) {
      dialog.close();
      onSignedOut();
      return;
    }
    showFailure(el("saleDialogError"), failureOf(error));
  }

  function setMode(next) {
    mode = next;
    dialog.dataset.mode = next;
    showFailure(el("saleDialogError"), null);
    const sale = shown?.sale;
    const open = sale && isAdmin() && !sale.voided_at;
    const left = shown?.lines.some((line) => line.left > 0);
    el("saleActions").hidden = !sale || next !== "view";
    el("startReturn").hidden = !open || !left;
    el("startVoid").hidden =
      !open || shown.returns.length > 0 || !shown.shifts.some((shift) => shift.id === sale.shift_id);
    el("refundForm").hidden = next === "view";
    el("refundShiftField").hidden = next !== "return";
    el("refundCardField").hidden = !sale || paidBy(sale, "card") === 0;
    if (next !== "view") {
      el("refundReason").value = "";
      el("refundCard").value = "";
      const label = next === "return" ? ["سجل المرتجع", "Save the return"] : ["إلغاء البيعة", "Void the sale"];
      el("refundSubmit").innerHTML = bi(...label);
      el("refundReason").focus();
    }
    renderReturnTotal();
  }

  async function load(saleId) {
    shown = null;
    el("saleTitle").textContent = "";
    el("saleBody").innerHTML = skeletonLines(6);
    setMode("view");
    try {
      const [sale, returns] = await Promise.all([api.sale(saleId), api.returns(saleId)]);
      const shifts = isAdmin() ? await api.shifts({ locationId: sale.location_id, status: "open" }) : [];
      shown = { sale, returns, shifts, lines: withUnitsLeft(sale, returns) };
      el("saleTitle").textContent = sale.reference;
      el("saleBody").innerHTML = saleHtml({ ...shown, names });
      el("refundShift").innerHTML = shiftOptions(shifts, shiftId() ?? sale.shift_id);
      setMode("view");
    } catch (error) {
      el("saleBody").innerHTML = "";
      fail(error);
    }
  }

  function returnLines() {
    return [...el("saleBody").querySelectorAll("[data-line]")].map((input) => ({
      sale_line_id: Number(input.dataset.line),
      quantity: parseQuantity(input.value),
    }));
  }

  function renderReturnTotal() {
    if (mode !== "return") {
      el("refundTotal").innerHTML = mode === "void" ? amountHtml(shown.sale.total_minor) : "";
      return;
    }
    const prices = new Map(shown.lines.map((line) => [line.id, line.unit_price_minor]));
    const total = returnLines().reduce(
      (sum, line) => sum + (line.quantity ?? 0) * prices.get(line.sale_line_id),
      0,
    );
    el("refundTotal").innerHTML = amountHtml(total);
  }

  function refuse(ar, en) {
    showFailure(el("saleDialogError"), { titleAr: ar, titleEn: en, bodyAr: "", bodyEn: "" });
  }

  // null when something is missing, with the reason on screen
  function refundBody() {
    const reason = el("refundReason").value.trim();
    if (reason.length < 3) {
      refuse("اكتب السبب", "Enter the reason");
      return null;
    }
    const typed = el("refundCard").value.trim();
    const card = typed ? parseAmount(typed) : undefined;
    if (card === null) {
      refuse("المبلغ اللي هيرجع على البطاقة مش مفهوم", "The card amount is not a number");
      return null;
    }
    const body = { reason, refund_card_minor: card };
    if (mode === "void") {
      return body;
    }
    const lines = returnLines();
    if (lines.some((line) => line.quantity === null)) {
      refuse("اكتب الكميات أرقام صحيحة", "Quantities must be whole numbers");
      return null;
    }
    body.lines = lines.filter((line) => line.quantity > 0);
    if (!body.lines.length) {
      refuse("اكتب الكمية اللي راجعة قدام الصنف", "Enter how many units came back");
      return null;
    }
    body.shift_id = Number(el("refundShift").value);
    if (!body.shift_id) {
      refuse("المرتجع محتاج وردية مفتوحة في الفرع", "A return needs an open shift at the branch");
      return null;
    }
    return body;
  }

  async function submit() {
    const body = refundBody();
    if (!body) {
      return;
    }
    const saleId = shown.sale.id;
    try {
      if (mode === "void") {
        await api.voidSale(saleId, body);
      } else {
        // the same reference until the server answers, so a retry does not refund twice
        const reference = references.get(saleId) ?? newReference();
        references.set(saleId, reference);
        await api.returnGoods(saleId, { ...body, client_reference: reference });
        references.delete(saleId);
      }
    } catch (error) {
      const failure = error.status === 409 ? failureOf(error) : null;
      if (failure?.key === "used_reference" || failure?.key === "voided") {
        references.delete(saleId);
        await load(saleId);
      }
      fail(error);
      return;
    }
    await load(saleId);
    onChange();
  }

  el("startReturn").addEventListener("click", () => setMode("return"));
  el("startVoid").addEventListener("click", () => setMode("void"));
  el("refundCancel").addEventListener("click", () => setMode("view"));
  el("saleBody").addEventListener("input", renderReturnTotal);
  el("refundForm").addEventListener("submit", (event) => {
    event.preventDefault();
    whileBusy(el("refundSubmit"), submit);
  });
  el("reprintSale").addEventListener("click", () =>
    whileBusy(el("reprintSale"), () => printReceipt(api, shown.sale.id, true).catch(fail)),
  );
  el("saleClose").addEventListener("click", () => dialog.close());

  return {
    open(saleId) {
      dialog.showModal();
      return load(saleId);
    },
  };
}
