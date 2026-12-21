import { createApi } from "./api.js";
import { emptyCart } from "./cart.js";
import { bi, esc } from "./text.js";
import { el, failureOf, shortEmail, showNotice } from "./ui.js";

const STORE_KEY = "retail-ops.till.v2";
// what must survive a reload. The token is not here
const KEPT = ["branchId", "deviceId", "cart", "pending", "reference", "cashReference"];

export const api = createApi();

export const state = {
  view: "signin",
  identity: null,
  locations: [],
  branchId: null,
  deviceId: null,
  shift: null,
  products: [],
  stock: new Map(),
  cart: emptyCart(),
  reference: null,
  cashReference: null,
  pending: null,
};

export function persist() {
  const kept = Object.fromEntries(KEPT.map((name) => [name, state[name]]));
  window.localStorage.setItem(STORE_KEY, JSON.stringify(kept));
}

export function restore() {
  try {
    Object.assign(state, JSON.parse(window.localStorage.getItem(STORE_KEY)) ?? {});
  } catch {
    window.localStorage.removeItem(STORE_KEY);
  }
}

function branch() {
  return state.locations.find((location) => location.id === state.branchId) ?? null;
}

export function branchName() {
  const location = branch();
  return location ? `${location.name} · ${location.code}` : "";
}

const PANELS = {
  signin: "signInPanel",
  loading: "loadingPanel",
  branch: "branchPanel",
  openShift: "shiftPanel",
  sell: "tillGrid",
  unconfirmed: "unconfirmedPanel",
  done: "donePanel",
  sales: "salesPanel",
  close: "closePanel",
};

function renderHeader() {
  const idle = Boolean(state.shift) && ["sell", "done"].includes(state.view);
  el("signOut").hidden = !state.identity;
  for (const id of ["openSales", "openCash", "openClose"]) {
    el(id).hidden = !idle;
  }
  const parts = [];
  if (state.identity && branch()) {
    parts.push(`<span class="meta">${bi("الفرع", "Branch")}<b>${esc(branchName())}</b></span>`);
  }
  if (state.identity) {
    const name = esc(shortEmail(state.identity.email));
    parts.push(`<span class="meta">${bi("الموظف", "Cashier")}<b>${name}</b></span>`);
  }
  if (state.shift) {
    parts.push(`<span class="meta">${bi("الوردية", "Shift")}<b class="num">#${state.shift.id}</b></span>`);
  }
  el("headerMeta").innerHTML = parts.join("");
}

export function goTo(view) {
  state.view = view;
  for (const [name, id] of Object.entries(PANELS)) {
    el(id).hidden = name !== view;
  }
  renderHeader();
}

export function askSignIn() {
  api.forget();
  state.identity = null;
  state.shift = null;
  goTo("signin");
  showNotice({
    ar: "الجلسة انتهت، سجل الدخول تاني. السلة محفوظة.",
    en: "The session ended. Sign in again, the cart is kept.",
  });
}

// null when the session ended and the sign-in is on screen
export function failureOrSignIn(error) {
  if (error.status === 401) {
    askSignIn();
    return null;
  }
  return failureOf(error);
}

// for a screen that could not load: the reason, with a button to try again
export function loadingFailed(error, retry) {
  const failure = failureOrSignIn(error);
  if (failure) {
    showNotice(
      { ar: `${failure.titleAr}. ${failure.bodyAr}`, en: `${failure.titleEn}. ${failure.bodyEn}` },
      "danger",
      retry,
    );
  }
}
