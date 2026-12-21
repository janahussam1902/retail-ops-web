/**
 * Text normalisation and fuzzy matching for Arabic (including Egyptian spelling) and English.
 * Used by product search and by the offline assistant so a misspelled word still lands.
 */

const DIACRITICS = /[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]/g;
const TATWEEL = /\u0640/g;
const ARABIC_DIGITS = /[\u0660-\u0669]/g;
const PERSIAN_DIGITS = /[\u06F0-\u06F9]/g;

export function normalize(input: string): string {
  return input
    .toLowerCase()
    .replace(DIACRITICS, "")
    .replace(TATWEEL, "")
    .replace(ARABIC_DIGITS, (d) => String(d.charCodeAt(0) - 0x0660))
    .replace(PERSIAN_DIGITS, (d) => String(d.charCodeAt(0) - 0x06f0))
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ة/g, "ه")
    .replace(/ى/g, "ي")
    .replace(/ؤ/g, "و")
    .replace(/ئ/g, "ي")
    .replace(/ء/g, "")
    .replace(/[^\p{L}\p{N}\s.]/gu, " ")
    // stretched letters typed for emphasis: "مبيعااات" -> "مبيعات"
    .replace(/(\p{L})\1{2,}/gu, "$1")
    .replace(/\s+/g, " ")
    .trim();
}

export function tokens(input: string): string[] {
  return normalize(input)
    .split(" ")
    .filter(Boolean);
}

/** Optimal string alignment distance (Levenshtein plus adjacent transpositions). */
export function editDistance(a: string, b: string, max = Infinity): number {
  if (a === b) return 0;
  const al = a.length;
  const bl = b.length;
  if (Math.abs(al - bl) > max) return max + 1;
  if (!al) return bl;
  if (!bl) return al;
  let prevPrev = new Array<number>(bl + 1).fill(0);
  let prev = Array.from({ length: bl + 1 }, (_, j) => j);
  let curr = new Array<number>(bl + 1).fill(0);
  for (let i = 1; i <= al; i++) {
    curr[0] = i;
    let rowMin = curr[0];
    for (let j = 1; j <= bl; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let value = Math.min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        value = Math.min(value, prevPrev[j - 2] + 1);
      }
      curr[j] = value;
      if (value < rowMin) rowMin = value;
    }
    if (rowMin > max) return max + 1;
    [prevPrev, prev, curr] = [prev, curr, prevPrev];
  }
  return prev[bl];
}

/** Errors a word of this length may carry and still count as the same word. */
export function tolerance(length: number): number {
  if (length <= 2) return 0;
  if (length <= 4) return 1;
  if (length <= 8) return 2;
  return 3;
}

/** 1 for equal words, 0 for unrelated; respects the tolerance for the word length. */
export function wordSimilarity(a: string, b: string): number {
  if (a === b) return 1;
  if (!a || !b) return 0;
  // a typed prefix of a longer word ("مبيع" for "مبيعات") is a strong match
  if (b.startsWith(a) && a.length >= 3) return 0.85 + 0.15 * (a.length / b.length);
  // the Arabic definite article and attached prepositions
  const stripped = (w: string) => w.replace(/^(وال|بال|فال|كال|لل|ال)/, "");
  const sa = stripped(a);
  const sb = stripped(b);
  if (sa === sb && sa.length >= 2) return 0.95;
  const allowed = tolerance(Math.max(sa.length, sb.length));
  const distance = editDistance(sa, sb, allowed);
  if (distance > allowed) return 0;
  return 1 - distance / Math.max(sa.length, sb.length, 1);
}

/**
 * How well a short query matches a longer text: each query word finds its best partner
 * in the text, and the average is weighted by word length.
 */
export function similarity(query: string, text: string): number {
  const q = query.split(" ").filter(Boolean);
  const t = text.split(" ").filter(Boolean);
  if (!q.length || !t.length) return 0;
  let weighted = 0;
  let weights = 0;
  for (const word of q) {
    let best = 0;
    for (const candidate of t) {
      const s = wordSimilarity(word, candidate);
      if (s > best) best = s;
      if (best === 1) break;
    }
    const weight = Math.max(word.length, 2);
    weighted += best * weight;
    weights += weight;
  }
  return weighted / weights;
}

/** Best fuzzy hit of a phrase inside a token list; returns the score in 0..1. */
export function phraseScore(phrase: string, words: string[]): number {
  const parts = phrase.split(" ");
  if (parts.length === 1) {
    let best = 0;
    for (const word of words) best = Math.max(best, wordSimilarity(word, parts[0]));
    return best;
  }
  let best = 0;
  for (let i = 0; i + parts.length <= words.length; i++) {
    let sum = 0;
    for (let k = 0; k < parts.length; k++) sum += wordSimilarity(words[i + k], parts[k]);
    best = Math.max(best, sum / parts.length);
  }
  return best;
}
