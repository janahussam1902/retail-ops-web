import { esc, toAsciiDigits } from "./text.js";

const CURRENCY_AR = "ج.م";

export function formatMinor(minor) {
  const value = Math.round(Number(minor) || 0);
  const absolute = Math.abs(value);
  const major = Math.floor(absolute / 100);
  const fraction = String(absolute % 100).padStart(2, "0");
  return `${value < 0 ? "-" : ""}${major.toLocaleString("en-US")}.${fraction}`;
}

export function amountHtml(minor) {
  return `<span class="amount-group"><span class="amount">${esc(formatMinor(minor))}</span> <span class="currency">${CURRENCY_AR}</span></span>`;
}

// null when it is not an amount. A comma only groups thousands, so 12,5 is refused
export function parseAmount(input) {
  const text = toAsciiDigits(input)
    .replace(/\s/g, "")
    .replace(/٫/g, ".")
    .replace(/٬/g, ",");
  if (!/^(\d{1,9}|\d{1,3}(,\d{3}){1,2})?(\.\d{0,2})?$/.test(text) || !/\d/.test(text)) {
    return null;
  }
  const [major, fraction = ""] = text.replace(/,/g, "").split(".");
  return Number(major || 0) * 100 + Number(fraction.padEnd(2, "0"));
}

export function changeDue(tenderedMinor, totalMinor) {
  return Math.max(0, tenderedMinor - totalMinor);
}

export function shortfall(tenderedMinor, totalMinor) {
  return Math.max(0, totalMinor - tenderedMinor);
}
