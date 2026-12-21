const HTML_ESCAPES = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

const ARABIC_DIGITS = {
  "\u0660": "0",
  "\u0661": "1",
  "\u0662": "2",
  "\u0663": "3",
  "\u0664": "4",
  "\u0665": "5",
  "\u0666": "6",
  "\u0667": "7",
  "\u0668": "8",
  "\u0669": "9",
  "\u06f0": "0",
  "\u06f1": "1",
  "\u06f2": "2",
  "\u06f3": "3",
  "\u06f4": "4",
  "\u06f5": "5",
  "\u06f6": "6",
  "\u06f7": "7",
  "\u06f8": "8",
  "\u06f9": "9",
};

const ARABIC_FOLDING = [
  [/[\u064b-\u0655\u0670]/g, ""],
  [/[\u0623\u0625\u0622\u0671]/g, "\u0627"],
  [/\u0649/g, "\u064a"],
  [/\u0629/g, "\u0647"],
  [/\u0624/g, "\u0648"],
  [/\u0626/g, "\u064a"],
];

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => HTML_ESCAPES[character]);
}

export function toAsciiDigits(value) {
  return String(value ?? "").replace(/[\u0660-\u0669\u06f0-\u06f9]/g, (digit) => ARABIC_DIGITS[digit]);
}

export function foldArabic(value) {
  let folded = String(value ?? "").toLowerCase();
  for (const [pattern, replacement] of ARABIC_FOLDING) {
    folded = folded.replace(pattern, replacement);
  }
  return folded.replace(/\s+/g, " ").trim();
}

export function bi(ar, en) {
  return `<span class="lbl"><span class="ar">${esc(ar)}</span><span class="en" dir="ltr">${esc(en)}</span></span>`;
}
