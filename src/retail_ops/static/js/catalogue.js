// products and stock of the branch, the search box and the cart
import {
  addToCart,
  emptyCart,
  isCartEmpty,
  lineTotal,
  parseQuantity,
  repriceCart,
  setQuantity,
} from "./cart.js";
import { formatMinor } from "./money.js";
import { findExact, isBarcode, searchProducts } from "./search.js";
import { bi, esc, toAsciiDigits } from "./text.js";
import { api, failureOrSignIn, loadingFailed, persist, state } from "./till-state.js";
import { el, emptyRow, showNotice, skeletonLines } from "./ui.js";

const MAX_AGE = 5 * 60 * 1000;

const search = { results: [], active: 0, picked: false };
let loadedAt = 0;
let onCartChange = () => {};

export function focusSearch() {
  el("searchInput").focus();
}

export function productName(productId) {
  return state.products.find((product) => product.id === productId)?.name ?? `#${productId}`;
}

export async function loadCatalogue() {
  const hint = el("catalogueHint");
  if (!loadedAt) {
    hint.innerHTML = skeletonLines(1);
  }
  try {
    const [products, stock] = await Promise.all([api.products(), api.stock(state.branchId)]);
    state.products = products;
    state.stock = new Map(stock.map((row) => [row.product_id, row.quantity]));
    loadedAt = Date.now();
    const count = products.filter((product) => product.is_active).length;
    hint.innerHTML = bi(`${count} صنف`, `${count} items`);
    saveCart(repriceCart(state.cart, products), false);
  } catch (error) {
    hint.textContent = "";
    loadingFailed(error, loadCatalogue);
  }
}

export function refreshCatalogue() {
  if (Date.now() - loadedAt > MAX_AGE) {
    loadCatalogue();
  }
}

export function forgetCatalogue() {
  loadedAt = 0;
  state.products = [];
  state.stock = new Map();
}

export function takeFromStock(lines) {
  for (const line of lines) {
    state.stock.set(line.product_id, (state.stock.get(line.product_id) ?? 0) - line.quantity);
  }
}

export function saveCart(cart, edited = true) {
  state.cart = cart;
  persist();
  renderCart();
  onCartChange(edited);
}

export function clearCart() {
  saveCart(emptyCart());
}

// search

function resultHtml(product, index) {
  const held = state.stock.get(product.id) ?? 0;
  const stock =
    held > 0
      ? `<span class="badge">${held}</span>`
      : `<span class="badge danger">${bi("نفد", "Out")}</span>`;
  const price =
    product.price_minor > 0
      ? `<span class="price">${formatMinor(product.price_minor)}</span>`
      : `<span class="badge warn">${bi("بدون سعر", "No price")}</span>`;
  return `<li role="option" id="result-${index}" data-index="${index}" aria-selected="${index === search.active}">
    <span class="name">${esc(product.name)} <span class="sku">${esc(product.sku)}</span></span>${stock}${price}</li>`;
}

function renderResults() {
  const open = search.results.length > 0;
  const input = el("searchInput");
  input.setAttribute("aria-expanded", String(open));
  input.setAttribute("aria-activedescendant", open ? `result-${search.active}` : "");
  el("results").hidden = !open;
  el("results").innerHTML = search.results.map(resultHtml).join("");
}

function setResults(results) {
  Object.assign(search, { results, active: 0, picked: false });
  renderResults();
}

function clearSearch() {
  el("searchInput").value = "";
  setResults([]);
}

function add(product) {
  clearSearch();
  saveCart(addToCart(state.cart, product));
  focusSearch();
  const unpriced = {
    ar: `الصنف ${product.sku} مالوش سعر، والسيرفر هيرفض بيعه.`,
    en: `Item ${product.sku} has no price and the server will refuse it.`,
  };
  showNotice(product.price_minor > 0 ? null : unpriced);
}

async function addScanned(code) {
  // cleared first, the next scan can start before the answer
  clearSearch();
  try {
    const product = await api.productByBarcode(code);
    if (!state.products.some((known) => known.id === product.id)) {
      state.products.push(product);
    }
    add(product);
  } catch (error) {
    const failure = failureOrSignIn(error);
    if (failure?.key === "not_found") {
      showNotice({ ar: `مفيش صنف بالكود ${code}.`, en: `No item has the code ${code}.` });
    } else if (failure) {
      showNotice({
        ar: `${failure.titleAr}. ${failure.bodyAr}`,
        en: `${failure.titleEn}. ${failure.bodyEn}`,
      });
    }
  }
}

function enterSearch() {
  const typed = toAsciiDigits(el("searchInput").value).trim();
  const choice = search.results[search.active];
  const exact = search.picked ? choice : findExact(state.products, typed);
  if (exact) {
    add(exact);
  } else if (isBarcode(typed)) {
    addScanned(typed);
  } else if (choice) {
    add(choice);
  } else if (typed && !loadedAt) {
    showNotice({ ar: "الأصناف لسه بتتحمل، جرّب تاني بعد لحظة.", en: "Items are still loading, try again in a moment." });
  } else if (typed) {
    showNotice({ ar: "مفيش صنف بالاسم أو الكود ده.", en: "No item matches that name or code." });
  }
}

function moveChoice(step) {
  const count = search.results.length;
  if (count) {
    search.active = (search.active + step + count) % count;
    search.picked = true;
    renderResults();
  }
}

const SEARCH_KEYS = {
  ArrowDown: () => moveChoice(1),
  ArrowUp: () => moveChoice(-1),
  Enter: enterSearch,
  Escape: clearSearch,
};

// cart

function lineHtml(line) {
  const held = state.stock.get(line.product_id) ?? 0;
  const short = loadedAt > 0 && line.quantity > held;
  const name = esc(line.name);
  return `<tr class="cart-row" tabindex="0" data-product="${line.product_id}">
    <td>${name} <span class="sku mono">${esc(line.sku)}</span>
      ${short ? `<span class="line-warn">${bi(`المتاح ${held}`, `${held} in stock`)}</span>` : ""}</td>
    <td><span class="qty">
      <button class="btn" type="button" data-step="-1" aria-label="قلل ${name}">−</button>
      <input class="num" type="text" inputmode="numeric" value="${line.quantity}" aria-label="كمية ${name}">
      <button class="btn" type="button" data-step="1" aria-label="زود ${name}">+</button>
    </span></td>
    <td class="num unit-price">${formatMinor(line.unit_price_minor)}</td>
    <td class="num">${formatMinor(lineTotal(line))}</td>
    <td><button class="btn btn-danger" type="button" data-remove aria-label="احذف ${name}">×</button></td>
  </tr>`;
}

function renderCart() {
  el("cartBody").innerHTML = isCartEmpty(state.cart)
    ? emptyRow(5, "امسح باركود أو ابحث عن صنف عشان تبدأ", "Scan or search for an item to start")
    : state.cart.lines.map(lineHtml).join("");
}

function changeQuantity(productId, quantity) {
  saveCart(setQuantity(state.cart, productId, quantity));
  const row = el("cartBody").querySelector(`[data-product="${productId}"]`);
  if (row) {
    row.focus();
  } else {
    focusSearch();
  }
}

function lineOf(target) {
  const productId = Number(target.closest("[data-product]")?.dataset.product);
  return state.cart.lines.find((line) => line.product_id === productId);
}

function cartClick(event) {
  const line = lineOf(event.target);
  const step = event.target.closest("[data-step]");
  if (line && step) {
    changeQuantity(line.product_id, line.quantity + Number(step.dataset.step));
  } else if (line && event.target.closest("[data-remove]")) {
    changeQuantity(line.product_id, 0);
  }
}

const ROW_KEYS = {
  "+": (line) => changeQuantity(line.product_id, line.quantity + 1),
  "=": (line) => changeQuantity(line.product_id, line.quantity + 1),
  "-": (line) => changeQuantity(line.product_id, line.quantity - 1),
  Delete: (line) => changeQuantity(line.product_id, 0),
  Backspace: (line) => changeQuantity(line.product_id, 0),
  ArrowDown: (line, row) => row.nextElementSibling?.focus(),
  ArrowUp: (line, row) => row.previousElementSibling?.focus(),
};

function cartKey(event) {
  if (event.target.matches("input") && event.key === "Enter") {
    event.target.blur();
  } else if (event.target.matches("tr") && event.key in ROW_KEYS) {
    event.preventDefault();
    ROW_KEYS[event.key](lineOf(event.target), event.target);
  }
}

export function wireCatalogue(onChange) {
  onCartChange = onChange;
  const input = el("searchInput");
  input.addEventListener("input", () => setResults(searchProducts(state.products, input.value)));
  input.addEventListener("keydown", (event) => {
    if (event.key in SEARCH_KEYS) {
      event.preventDefault();
      SEARCH_KEYS[event.key]();
    }
  });
  el("results").addEventListener("mousedown", (event) => {
    const row = event.target.closest("[data-index]");
    if (row) {
      event.preventDefault();
      add(search.results[Number(row.dataset.index)]);
    }
  });
  const body = el("cartBody");
  body.addEventListener("click", cartClick);
  body.addEventListener("keydown", cartKey);
  body.addEventListener("change", (event) => {
    const line = lineOf(event.target);
    changeQuantity(line.product_id, parseQuantity(event.target.value) ?? line.quantity);
  });
}
