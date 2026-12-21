import type { DateRange } from "../../shared/types";

export type RangePreset = "today" | "yesterday" | "7d" | "30d" | "month" | "lastMonth" | "90d" | "custom";

export function day(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export function addDays(value: string, delta: number): string {
  const [y, m, d] = value.split("-").map(Number);
  return day(new Date(y, m - 1, d + delta));
}

export function presetRange(preset: Exclude<RangePreset, "custom">, now = new Date()): DateRange {
  const today = day(now);
  switch (preset) {
    case "today":
      return { from: today, to: today };
    case "yesterday":
      return { from: addDays(today, -1), to: addDays(today, -1) };
    case "7d":
      return { from: addDays(today, -6), to: today };
    case "30d":
      return { from: addDays(today, -29), to: today };
    case "90d":
      return { from: addDays(today, -89), to: today };
    case "month":
      return { from: day(new Date(now.getFullYear(), now.getMonth(), 1)), to: today };
    case "lastMonth":
      return {
        from: day(new Date(now.getFullYear(), now.getMonth() - 1, 1)),
        to: day(new Date(now.getFullYear(), now.getMonth(), 0)),
      };
  }
}

export function shortDate(value: string, lang: "ar" | "en"): string {
  const [y, m, d] = value.split("-").map(Number);
  return new Date(y, m - 1, d).toLocaleDateString(lang === "ar" ? "ar-EG" : "en-GB", { day: "numeric", month: "short" });
}

export function dateTime(iso: string, lang: "ar" | "en"): string {
  return new Date(iso).toLocaleString(lang === "ar" ? "ar-EG" : "en-GB", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}
