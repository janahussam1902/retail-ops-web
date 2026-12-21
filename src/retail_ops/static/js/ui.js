import { HttpError, serverTime } from "./api.js";
import { describeFailure } from "./errors.js";
import { bi, esc } from "./text.js";

export const el = (id) => document.getElementById(id);

export function failureOf(error) {
  if (!(error instanceof HttpError)) {
    throw error;
  }
  return describeFailure(error);
}

export function showFailure(node, failure) {
  node.hidden = !failure;
  if (!failure) {
    node.innerHTML = "";
    return;
  }
  node.innerHTML = `<h3>${bi(failure.titleAr, failure.titleEn)}</h3>
    <p>${bi(failure.bodyAr, failure.bodyEn)}</p>
    ${failure.detail ? `<p class="detail" dir="ltr">${esc(failure.detail)}</p>` : ""}`;
}

let retryNotice = null;

export function showNotice(message, tone = "warn", retry = null) {
  el("notice").hidden = !message;
  retryNotice = retry;
  if (message) {
    el("notice").className = `banner ${tone}`;
    el("noticeText").innerHTML = bi(message.ar, message.en);
    el("noticeRetry").hidden = !retry;
  }
}

export function wireNotice() {
  el("noticeRetry").addEventListener("click", () => {
    const retry = retryNotice;
    showNotice(null);
    retry?.();
  });
  window.addEventListener("unhandledrejection", () =>
    showNotice(
      { ar: "حصل خطأ في الشاشة. حدّث الصفحة.", en: "The screen hit an error. Reload the page." },
      "danger",
    ),
  );
}

// branches this user can work in, null ids = all of them
export function allowedBranches(locations, identity) {
  const ids = identity.location_ids;
  return locations.filter(
    (location) =>
      location.kind === "branch" && location.is_active && (!ids || ids.includes(location.id)),
  );
}

export function skeletonRows(columns, count = 6) {
  const cells = `<td><span class="skeleton"></span></td>`.repeat(columns);
  return `<tr class="skeleton-row" aria-hidden="true">${cells}</tr>`.repeat(count);
}

export function skeletonLines(count = 3) {
  return `<div class="skeleton-lines" aria-hidden="true">${`<span class="skeleton"></span>`.repeat(count)}</div>`;
}

export function emptyRow(columns, ar, en) {
  return `<tr><td colspan="${columns}" class="empty">${bi(ar, en)}</td></tr>`;
}

export function timeLabel(value) {
  const when = serverTime(value);
  return when ? when.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "";
}

export function dateTimeLabel(value) {
  const when = serverTime(value);
  return when ? `${when.toLocaleDateString("en-GB")} ${timeLabel(value)}` : "";
}

export function shortEmail(email) {
  return String(email ?? "").split("@")[0];
}

// keeps the button off until the request ends, so one click sends one request
export async function whileBusy(button, work) {
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  try {
    return await work();
  } finally {
    button.disabled = false;
    button.removeAttribute("aria-busy");
  }
}

export function askConfirm(title, body) {
  const dialog = el("confirmDialog");
  el("confirmTitle").innerHTML = bi(...title);
  el("confirmBody").innerHTML = bi(...body);
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "yes"), { once: true });
  });
}

export async function printReceipt(api, saleId, reprint) {
  const text = await api.receipt(saleId, reprint);
  el("receipt").textContent = text;
  window.print();
}
