import { createApi } from "./api.js";
import { buildAttention, classifyStock, fillMissingStock, mergeById, routeText } from "./board.js";
import { formatMinor } from "./money.js";
import { createSaleDialog } from "./sale-dialog.js";
import { createSalesList } from "./sales-list.js";
import { wireSignIn } from "./sign-in.js";
import { createTable } from "./table.js";
import { bi, esc } from "./text.js";
import {
  allowedBranches,
  askConfirm,
  el,
  failureOf,
  shortEmail,
  showNotice,
  skeletonLines,
  whileBusy,
  wireNotice,
} from "./ui.js";

const REFRESH_EVERY = 60 * 1000;
const THRESHOLD_KEY = "retail-ops.board.threshold";
const BRANCH_KEY = "retail-ops.board.branch";
const ATTENTION_SHOWN = 10;

const api = createApi();

const state = {
  identity: null,
  locations: [],
  products: new Map(),
  stock: [],
  transfers: [],
  shifts: [],
  report: null,
  branchId: null,
  threshold: 10,
  turn: 0,
  loaded: false,
};

const isAdmin = () => state.identity?.role === "admin";
const productName = (productId) => state.products.get(productId)?.name ?? `#${productId}`;
const branches = () => allowedBranches(state.locations, state.identity);

const STATUS = {
  ready: ["جاهز للصرف", "Ready", "warn"],
  in_transit: ["في الطريق", "In transit", "warn"],
  done: ["تم", "Done", "ok"],
  cancelled: ["ملغي", "Cancelled", ""],
};

const STOCK_BADGE = {
  out: ["نفد", "Out", "danger"],
  low: ["قرب يخلص", "Low", "warn"],
  ok: ["متاح", "OK", "ok"],
};

const ACTIONS = {
  ready: {
    end: "from_location_code",
    label: ["صرف", "Dispatch"],
    title: ["صرف التحويل؟", "Dispatch the transfer?"],
    body: (transfer) => [
      `هيتخصم ${transfer.lines.length} صنف من ${transfer.from_location_code}.`,
      `${transfer.lines.length} lines leave ${transfer.from_location_code}.`,
    ],
    run: api.dispatchTransfer,
  },
  in_transit: {
    end: "to_location_code",
    label: ["استلام", "Receive"],
    title: ["استلام التحويل؟", "Receive the transfer?"],
    body: (transfer) => [
      `هيتضاف ${transfer.lines.length} صنف لمخزون ${transfer.to_location_code}.`,
      `${transfer.lines.length} lines are added to ${transfer.to_location_code}.`,
    ],
    run: api.receiveTransfer,
  },
};

function badge([ar, en, tone]) {
  return `<span class="badge ${tone}">${bi(ar, en)}</span>`;
}

// the source dispatches and the destination receives
function transferButton(transfer) {
  const action = ACTIONS[transfer.status];
  if (!action || state.identity.role === "viewer") {
    return "";
  }
  const ids = state.identity.location_ids;
  const location = state.locations.find((entry) => entry.code === transfer[action.end]);
  if (ids && !ids.includes(location?.id)) {
    return "";
  }
  return `<button class="btn btn-small" type="button" data-transfer="${transfer.id}">${bi(...action.label)}</button>`;
}

const transfersTable = createTable({
  name: "transfers",
  columns: 4,
  empty: ["مفيش تحويلات.", "No transfers."],
  rowHtml: (transfer) => `<tr>
    <td class="mono tight">${esc(transfer.reference)}</td>
    <td class="tight">${esc(routeText(transfer))}</td>
    <td>${badge(STATUS[transfer.status])}</td>
    <td>${transferButton(transfer)}</td>
  </tr>`,
});

const stockTable = createTable({
  name: "stock",
  columns: 4,
  empty: ["مفيش مخزون مسجل.", "No stock recorded."],
  rowHtml: (row) => `<tr>
    <td>${esc(productName(row.product_id))} <span class="mono footnote">${esc(row.sku)}</span></td>
    <td class="tight">${esc(row.location_code)}</td>
    <td class="num">${row.quantity}</td>
    <td>${badge(STOCK_BADGE[row.level])}</td>
  </tr>`,
});

function varianceHtml(shift) {
  if (shift.status === "open") {
    return `<span class="badge">${bi("مفتوحة", "Open")}</span>`;
  }
  if (shift.variance_minor === 0) {
    return `<span class="badge ok">${bi("مطابق", "Matches")}</span>`;
  }
  return `<span class="badge warn"><span class="num">${formatMinor(shift.variance_minor)}</span></span>`;
}

const amountOrDash = (minor) => (minor === null ? "-" : formatMinor(minor));

const shiftsTable = createTable({
  name: "shifts",
  columns: 5,
  empty: ["مفيش ورديات النهارده.", "No shifts today."],
  rowHtml: (shift) => `<tr>
    <td class="tight num">#${shift.id}</td>
    <td>${esc(shortEmail(shift.cashier_email))}</td>
    <td class="num">${amountOrDash(shift.expected_cash_minor)}</td>
    <td class="num">${amountOrDash(shift.closing_count_minor)}</td>
    <td>${varianceHtml(shift)}</td>
  </tr>`,
});

const saleDialog = createSaleDialog({
  api,
  isAdmin,
  shiftId: () => null,
  names: productName,
  onChange: () => loadBoard(),
  onSignedOut: askSignIn,
});

const salesList = createSalesList({
  api,
  body: el("salesBody"),
  more: el("salesMore"),
  onOpen: saleDialog.open,
  onError: boardFailed,
});

// rendering

function renderHeader() {
  el("signOut").hidden = !state.identity;
  el("headerMeta").innerHTML = state.identity
    ? `<span class="meta">${bi("الدخول", "Signed in")}<b>${esc(shortEmail(state.identity.email))}</b></span>`
    : "";
}

function renderKpis() {
  const report = state.report;
  const average = report.sales_count ? report.gross_minor / report.sales_count : 0;
  const waiting = state.transfers.filter((transfer) => transfer.status in ACTIONS).length;
  const cards = [
    ["عدد البيعات", "Sales", report.sales_count],
    ["إجمالي المبيعات", "Sales total", formatMinor(report.gross_minor)],
    ["متوسط الفاتورة", "Average sale", formatMinor(average)],
    ["كاش", "Cash", formatMinor(report.cash_minor)],
    ["بطاقة", "Card", formatMinor(report.card_minor)],
    ["مرتجعات", "Returned", formatMinor(report.returned_minor)],
    ["بيعات ملغية", "Voided sales", report.voided_count],
    ["تحويلات مستنية", "Transfers waiting", waiting],
  ];
  el("kpis").innerHTML = cards
    .map(([ar, en, value]) => `<div class="kpi">${bi(ar, en)}<span class="value">${value}</span></div>`)
    .join("");
  el("todayDate").textContent = report.date;
}

function attentionHtml(item) {
  const transfer = state.transfers.find((entry) => entry.id === item.transferId);
  const label = item.severity === "danger" ? ["عاجل", "Urgent"] : ["متابعة", "Follow up"];
  return `<li data-severity="${item.severity}">
    ${badge([...label, item.severity])}
    <span class="row-text"><span class="what">${esc(item.whatAr)}</span>
      <span class="what-en" dir="ltr">${esc(item.whatEn)}</span>
      <span class="why">${esc(item.why)}</span></span>
    ${transfer ? transferButton(transfer) : ""}
  </li>`;
}

function renderAttention(stockRows) {
  const items = buildAttention({
    shifts: state.shifts,
    transfers: state.transfers,
    stockRows,
    productName,
    threshold: state.threshold,
  });
  const rest = items.length - ATTENTION_SHOWN;
  el("attentionCount").textContent = items.length || "";
  const rows = items.slice(0, ATTENTION_SHOWN).map(attentionHtml);
  if (rest > 0) {
    rows.push(`<li class="footnote">${bi(`و${rest} كمان في الجداول تحت`, `${rest} more in the tables below`)}</li>`);
  }
  el("attentionList").innerHTML = rows.length
    ? rows.join("")
    : `<li class="empty">${bi("مفيش حاجة محتاجة متابعة دلوقتي.", "Nothing needs attention right now.")}</li>`;
}

function render() {
  const levels = ["out", "low", "ok"];
  const stockRows = state.stock
    .map((row) => ({ ...row, level: classifyStock(row.quantity, state.threshold) }))
    .sort((a, b) => levels.indexOf(a.level) - levels.indexOf(b.level) || a.quantity - b.quantity);
  renderKpis();
  renderAttention(stockRows);
  transfersTable.show(state.transfers);
  stockTable.show(stockRows);
  shiftsTable.show(state.shifts);
  el("updatedAt").innerHTML = `${bi("آخر تحديث", "Updated")}
    <span class="mono">${new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</span>`;
}

function renderLoading() {
  el("kpis").innerHTML = `<div class="kpi">${skeletonLines(2)}</div>`.repeat(8);
  el("attentionList").innerHTML = `<li>${skeletonLines(2)}</li>`.repeat(3);
  el("attentionCount").textContent = "";
  for (const table of [transfersTable, stockTable, shiftsTable]) {
    table.loading();
  }
}

// loading

async function loadTransfers() {
  const [ready, moving, latest] = await Promise.all([
    api.transfers({ status: "ready" }),
    api.transfers({ status: "in_transit" }),
    api.transfers({ limit: 50 }),
  ]);
  const code = state.locations.find((location) => location.id === state.branchId)?.code;
  return mergeById(ready, moving, latest).filter(
    (transfer) => !code || [transfer.from_location_code, transfer.to_location_code].includes(code),
  );
}

async function loadShifts(since) {
  if (!isAdmin()) {
    return [];
  }
  const [today, open] = await Promise.all([
    api.shifts({ locationId: state.branchId, since }),
    api.shifts({ locationId: state.branchId, status: "open" }),
  ]);
  return mergeById(today, open);
}

async function loadStock() {
  const [products, stock] = await Promise.all([api.products(), api.stock(state.branchId)]);
  const shown = branches().filter((location) => !state.branchId || location.id === state.branchId);
  const active = products.filter((product) => product.is_active);
  return {
    products: new Map(products.map((product) => [product.id, product])),
    stock: fillMissingStock(stock, shown, active),
  };
}

// full reads the stock and shows skeletons, the timer only refreshes what moves all day
async function loadBoard({ full = true } = {}) {
  state.turn += 1;
  const turn = state.turn;
  if (full) {
    state.loaded = false;
    renderLoading();
  }
  try {
    const report = await api.dailyReport(state.branchId);
    const filters = { locationId: state.branchId, since: report.starts_at };
    const [transfers, shifts, stock] = await Promise.all([
      loadTransfers(),
      loadShifts(report.starts_at),
      full ? loadStock() : {},
      full ? salesList.load(filters) : salesList.refresh(filters),
    ]);
    if (turn === state.turn) {
      Object.assign(state, { report, transfers, shifts, loaded: true, ...stock });
      render();
      showNotice(null);
    }
  } catch (error) {
    if (turn === state.turn) {
      boardFailed(error);
    }
  }
}

function askSignIn() {
  signOut();
  showNotice({ ar: "الجلسة انتهت، سجل الدخول تاني.", en: "The session ended. Sign in again." });
}

function boardFailed(error) {
  if (error.status === 401) {
    askSignIn();
    return;
  }
  const failure = failureOf(error);
  showNotice(
    { ar: `${failure.titleAr}. الأرقام ما اتحدثتش.`, en: `${failure.titleEn}. The figures were not updated.` },
    "danger",
    () => loadBoard(),
  );
}

function signOut() {
  api.forget();
  state.turn += 1;
  state.identity = null;
  salesList.clear();
  el("board").hidden = true;
  el("signInPanel").hidden = false;
  showNotice(null);
  renderHeader();
}

async function openBoard(identity) {
  state.identity = identity;
  el("signInPanel").hidden = true;
  el("board").hidden = false;
  el("shiftsPanel").hidden = !isAdmin();
  renderHeader();
  renderLoading();
  try {
    state.locations = await api.locations();
  } catch (error) {
    boardFailed(error);
    return;
  }
  if (!branches().some((location) => location.id === state.branchId)) {
    state.branchId = null;
  }
  el("branchFilter").innerHTML = `<option value="">كل الفروع</option>${branches()
    .map((location) => `<option value="${location.id}">${esc(location.name)} · ${esc(location.code)}</option>`)
    .join("")}`;
  el("branchFilter").value = state.branchId ?? "";
  await loadBoard();
}

async function moveTransfer(button) {
  const transfer = state.transfers.find((entry) => entry.id === Number(button.dataset.transfer));
  const action = ACTIONS[transfer.status];
  if (await askConfirm(action.title, action.body(transfer))) {
    try {
      await action.run(transfer.id);
    } catch (error) {
      boardFailed(error);
      return;
    }
    await loadBoard();
  }
}

function wire() {
  wireNotice();
  wireSignIn(api, openBoard);
  el("signOut").addEventListener("click", signOut);
  el("branchFilter").addEventListener("change", (event) => {
    state.branchId = Number(event.target.value) || null;
    window.localStorage.setItem(BRANCH_KEY, event.target.value);
    loadBoard();
  });
  el("thresholdInput").addEventListener("change", (event) => {
    const value = Number(event.target.value);
    if (Number.isInteger(value) && value >= 0) {
      state.threshold = value;
      window.localStorage.setItem(THRESHOLD_KEY, value);
      if (state.loaded) {
        render();
      }
    }
    event.target.value = state.threshold;
  });
  el("refreshBtn").addEventListener("click", () => whileBusy(el("refreshBtn"), () => loadBoard()));
  el("board").addEventListener("click", (event) => {
    const button = event.target.closest("[data-transfer]");
    if (button) {
      whileBusy(button, () => moveTransfer(button));
    }
  });
  window.setInterval(() => {
    if (document.visibilityState === "visible" && state.identity) {
      loadBoard({ full: !state.loaded });
    }
  }, REFRESH_EVERY);
}

state.branchId = Number(window.localStorage.getItem(BRANCH_KEY)) || null;
state.threshold = Number(window.localStorage.getItem(THRESHOLD_KEY) ?? 10);
el("thresholdInput").value = state.threshold;
wire();
renderHeader();
el("signInPanel").hidden = false;
