import { emptyCart } from "./cart.js";
import { focusSearch, forgetCatalogue, loadCatalogue, productName } from "./catalogue.js";
import { openCashDialog, showClose, wireDrawer } from "./drawer.js";
import { createSaleDialog } from "./sale-dialog.js";
import { createSalesList } from "./sales-list.js";
import { resumeSelling, startPayment, wireSell } from "./sell.js";
import { wireSignIn } from "./sign-in.js";
import { esc } from "./text.js";
import {
  api,
  askSignIn,
  failureOrSignIn,
  goTo,
  loadingFailed,
  persist,
  restore,
  state,
} from "./till-state.js";
import { allowedBranches, el, showFailure, showNotice, wireNotice } from "./ui.js";

const saleDialog = createSaleDialog({
  api,
  isAdmin: () => state.identity?.role === "admin",
  shiftId: () => state.shift?.id,
  names: productName,
  onChange: () => {
    loadCatalogue();
    salesList.refresh().catch(salesFailed);
  },
  onSignedOut: askSignIn,
});

const salesList = createSalesList({
  api,
  body: el("salesBody"),
  more: el("salesMore"),
  onOpen: saleDialog.open,
  onError: salesFailed,
});

// branch

async function loadBranches() {
  goTo("loading");
  try {
    state.locations = await api.locations();
  } catch (error) {
    loadingFailed(error, loadBranches);
    return;
  }
  const branches = allowedBranches(state.locations, state.identity);
  const known = branches.find((location) => location.id === state.branchId);
  if (state.pending && !known) {
    // it can only be looked up at the branch that made it
    signOut();
    showNotice({
      ar: "فيه بيعة مش مؤكدة على فرع تاني. سجل دخول بحساب من الفرع ده عشان تخلصها.",
      en: "There is an unconfirmed sale from another branch. Sign in with an account of that branch to finish it.",
    });
    return;
  }
  const chosen = known ?? (branches.length === 1 ? branches[0] : null);
  if (chosen) {
    await enterBranch(chosen.id);
  } else {
    chooseBranch();
  }
}

function chooseBranch() {
  const branches = allowedBranches(state.locations, state.identity);
  el("branchForm").hidden = !branches.length;
  el("noBranches").hidden = branches.length > 0;
  el("branchSelect").innerHTML = branches
    .map((location) => `<option value="${location.id}">${esc(location.name)} · ${esc(location.code)}</option>`)
    .join("");
  goTo("branch");
}

async function enterBranch(locationId) {
  state.branchId = locationId;
  persist();
  forgetCatalogue();
  goTo("loading");
  try {
    state.shift = await api.currentShift(locationId);
  } catch (error) {
    loadingFailed(error, () => enterBranch(locationId));
    return;
  }
  resumeSelling();
}

function signOut() {
  api.forget();
  // an unconfirmed sale stays for the next sign-in
  if (!state.pending) {
    state.cart = emptyCart();
    state.reference = null;
  }
  state.identity = null;
  state.shift = null;
  persist();
  showNotice(null);
  goTo("signin");
}

// sales of the shift

function salesFailed(error) {
  const failure = failureOrSignIn(error);
  if (failure) {
    showFailure(el("salesError"), failure);
  }
}

async function loadSales(filters) {
  showFailure(el("salesError"), null);
  try {
    await salesList.load({ locationId: state.branchId, ...filters });
  } catch (error) {
    salesList.clear();
    salesFailed(error);
  }
}

function openSales() {
  el("salesReference").value = "";
  goTo("sales");
  loadSales({ shiftId: state.shift.id });
}

function keys(event) {
  if (document.querySelector("dialog[open]")) {
    return;
  }
  const idle = state.shift && ["sell", "done"].includes(state.view);
  const actions = {
    F2: () => state.view === "sell" && focusSearch(),
    F3: () => startPayment("cash"),
    F4: () => startPayment("card"),
    F8: () => idle && openCashDialog(),
    F9: () => idle && showClose(),
  };
  if (event.key in actions) {
    event.preventDefault();
    actions[event.key]();
  } else if (state.view === "done" && /^\S$/u.test(event.key) && !event.ctrlKey && !event.metaKey) {
    // a scan on the finished sale starts the next one
    resumeSelling();
  }
}

function wire() {
  wireNotice();
  wireSell();
  wireDrawer({ onOpen: resumeSelling, onBack: resumeSelling });
  wireSignIn(api, (identity) => {
    state.identity = identity;
    return loadBranches();
  });
  el("branchForm").addEventListener("submit", (event) => {
    event.preventDefault();
    enterBranch(Number(el("branchSelect").value));
  });
  el("changeBranch").addEventListener("click", chooseBranch);
  el("signOut").addEventListener("click", signOut);
  el("openSales").addEventListener("click", openSales);
  el("openCash").addEventListener("click", openCashDialog);
  el("openClose").addEventListener("click", showClose);
  el("salesBack").addEventListener("click", resumeSelling);
  el("salesSearch").addEventListener("submit", (event) => {
    event.preventDefault();
    const reference = el("salesReference").value.trim().toUpperCase();
    loadSales(reference ? { reference } : { shiftId: state.shift.id });
  });
  document.addEventListener("keydown", keys);
  window.addEventListener("offline", () =>
    showNotice({ ar: "النت قطع. السلة محفوظة.", en: "The connection dropped. The cart is kept." }),
  );
  window.addEventListener("online", () => showNotice(null));
}

restore();
wire();
goTo("signin");
