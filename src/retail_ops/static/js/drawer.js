// opening the shift, cash in and out, closing
import { makeFailure } from "./errors.js";
import { formatMinor, parseAmount } from "./money.js";
import { newReference } from "./sale.js";
import { bi, esc } from "./text.js";
import { api, branchName, failureOrSignIn, goTo, loadingFailed, persist, state } from "./till-state.js";
import { askConfirm, el, showFailure, showNotice, whileBusy } from "./ui.js";

const NOT_AN_AMOUNT = makeFailure(
  "amount",
  ["المبلغ مش مفهوم", "اكتبه بالجنيه، مثلاً 500 أو 500.50."],
  ["The amount is not a number", "Enter it in pounds, for example 500 or 500.50."],
);

export async function showOpenShift() {
  goTo("loading");
  let devices;
  try {
    devices = await api.devices(state.branchId);
  } catch (error) {
    loadingFailed(error, showOpenShift);
    return;
  }
  el("deviceField").hidden = !devices.length;
  el("deviceSelect").innerHTML = devices
    .map((device) => `<option value="${device.id}">${esc(device.serial_number)}</option>`)
    .join("");
  if (devices.some((device) => device.id === state.deviceId)) {
    el("deviceSelect").value = state.deviceId;
  }
  el("shiftPanelBranch").textContent = branchName();
  showFailure(el("openShiftError"), null);
  goTo("openShift");
  el("floatInput").focus();
}

async function openShift(onOpen) {
  const floatMinor = parseAmount(el("floatInput").value);
  if (floatMinor === null) {
    showFailure(el("openShiftError"), NOT_AN_AMOUNT);
    return;
  }
  state.deviceId = Number(el("deviceSelect").value) || null;
  try {
    state.shift = await api.openShift({
      location_id: state.branchId,
      opening_float_minor: floatMinor,
      device_id: state.deviceId,
    });
  } catch (error) {
    const failure = failureOrSignIn(error);
    if (failure) {
      showFailure(el("openShiftError"), failure);
    }
    return;
  }
  persist();
  onOpen();
}

// cash in and out

export function openCashDialog() {
  el("cashForm").reset();
  showFailure(el("cashError"), null);
  el("cashDialog").showModal();
  el("cashAmount").focus();
}

function keepCashReference(reference) {
  state.cashReference = reference;
  persist();
}

async function moveCash() {
  const amount = parseAmount(el("cashAmount").value);
  if (!amount) {
    showFailure(el("cashError"), NOT_AN_AMOUNT);
    return;
  }
  const direction = el("cashForm").elements.direction.value;
  // kept until the server answers, so a retry is not a second movement
  keepCashReference(state.cashReference ?? newReference());
  try {
    await api.moveCash(state.shift.id, {
      client_reference: state.cashReference,
      direction,
      amount_minor: amount,
      reason: el("cashReason").value.trim(),
    });
  } catch (error) {
    cashFailed(failureOrSignIn(error));
    return;
  }
  keepCashReference(null);
  el("cashDialog").close();
  const text = formatMinor(amount);
  showNotice(
    direction === "in"
      ? { ar: `دخل الدرج ${text} ج.م.`, en: `${text} EGP was put in the drawer.` }
      : { ar: `خرج من الدرج ${text} ج.م.`, en: `${text} EGP was taken out of the drawer.` },
    "ok",
  );
}

function cashFailed(failure) {
  if (!failure) {
    el("cashDialog").close();
    return;
  }
  if (failure.key === "used_reference") {
    keepCashReference(null);
  }
  showFailure(el("cashError"), failure);
}

// close

export function showClose() {
  el("countedInput").value = "";
  el("closeForm").hidden = false;
  el("closeResult").hidden = true;
  el("closePanelShift").textContent = `${branchName()} · #${state.shift.id}`;
  showFailure(el("closeError"), null);
  showNotice(null);
  goTo("close");
  el("countedInput").focus();
}

function closeResultHtml(result) {
  const rows = [
    ["العهدة", "Float", result.shift.opening_float_minor],
    ["مبيعات كاش بعد خصم الباقي", "Cash sales less change", result.cash_sales_minor],
    ["رجع من بيعات ملغية", "Refunded on voids", -result.refunds_minor],
    ["رجع من مرتجعات", "Refunded on returns", -result.cash_returned_minor],
    ["دخل الدرج", "Put in", result.cash_in_minor],
    ["خرج من الدرج", "Taken out", -result.cash_out_minor],
    ["المتوقع في الدرج", "Expected in drawer", result.expected_cash_minor],
    ["المعدود", "Counted", result.shift.closing_count_minor],
  ];
  const items = rows
    .map(
      ([ar, en, minor]) =>
        `<div class="meta">${bi(ar, en)}<b class="num">${formatMinor(minor)}</b></div>`,
    )
    .join("");
  const variance = formatMinor(result.variance_minor);
  const verdict =
    result.variance_minor === 0
      ? `<p class="banner ok">${bi("الدرج مطابق للمتوقع", "The drawer matches the expected cash")}</p>`
      : `<p class="banner warn">${bi(`فرق ${variance} ج.م مسجل على الوردية`, `A variance of ${variance} EGP is saved on the shift`)}</p>`;
  return `${verdict}<div class="shift-strip">${items}</div>`;
}

async function closeShift() {
  const counted = parseAmount(el("countedInput").value);
  if (counted === null) {
    showFailure(el("closeError"), NOT_AN_AMOUNT);
    return;
  }
  const text = formatMinor(counted);
  const sure = await askConfirm(
    ["تقفل الوردية؟", "Close the shift?"],
    [
      `المعدود في الدرج ${text} ج.م، ومش هيتعدل بعد الإغلاق.`,
      `${text} EGP counted. It cannot be changed afterwards.`,
    ],
  );
  if (!sure) {
    return;
  }
  let result;
  try {
    result = await api.closeShift(state.shift.id, counted);
  } catch (error) {
    await closeFailed(failureOrSignIn(error));
    return;
  }
  state.shift = null;
  goTo("close");
  el("closeForm").hidden = true;
  el("closeSummary").innerHTML = closeResultHtml(result);
  el("closeResult").hidden = false;
  el("nextShift").focus();
}

async function closeFailed(failure) {
  if (failure?.key !== "shift_closed") {
    if (failure) {
      showFailure(el("closeError"), failure);
    }
    return;
  }
  // an earlier try got through without an answer
  state.shift = null;
  await showOpenShift();
  showNotice({
    ar: "الوردية اتقفلت بالفعل. المتوقع والفرق عند المدير في لوحة الفرع.",
    en: "The shift is already closed. The manager sees its figures on the branch board.",
  });
}

export function wireDrawer({ onOpen, onBack }) {
  const forms = [
    ["openShiftForm", "openShiftSubmit", () => openShift(onOpen)],
    ["cashForm", "cashSubmit", moveCash],
    ["closeForm", "closeSubmit", closeShift],
  ];
  for (const [form, button, work] of forms) {
    el(form).addEventListener("submit", (event) => {
      event.preventDefault();
      whileBusy(el(button), work);
    });
  }
  el("cashCancel").addEventListener("click", () => el("cashDialog").close());
  el("closeCancel").addEventListener("click", onBack);
  el("nextShift").addEventListener("click", showOpenShift);
}
