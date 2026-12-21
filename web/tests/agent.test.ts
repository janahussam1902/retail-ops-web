import { describe, expect, it } from "vitest";
import { parse } from "../src/agent/local";
import { analyze } from "../shared/insights";
import type { AnalyticsDataset } from "../shared/types";
import { addDays, day } from "../src/app/dates";

const today = day(new Date());

describe("offline assistant", () => {
  it.each([
    ["مبيعاات النهارده", "sales"],
    ["اعمل ايه عشان ازود البيع", "advice"],
    ["ايه اللي هيخلص", "stock"],
    ["salse today", "sales"],
  ])("%s → %s", (text, intent) => {
    const scores = parse(text).scores;
    expect(Object.entries(scores).sort((a, b) => b[1] - a[1])[0][0]).toBe(intent);
  });

  it("finds pages, products and quantities in one message", () => {
    expect(parse("افتحلي المشتريات").page).toBe("purchases");
    expect(parse("ضيف 3 شيبسي")).toMatchObject({ qty: 3, rest: "شيبسي" });
    expect(parse("مبيعات امبارح").range).toEqual({ from: addDays(today, -1), to: addDays(today, -1) });
  });
});

describe("insights", () => {
  it("asks for data when there is none", () => {
    const empty = {
      range: { from: today, to: today },
      previous: { from: today, to: today },
      days: 1,
      kpis: { revenue: 0, orders: 0, items: 0, avgTicket: 0, grossProfit: 0, moneyIn: 0, moneyOut: 0, purchases: 0, expenses: 0, net: 0 },
      prevKpis: { revenue: 0, orders: 0, items: 0, avgTicket: 0, grossProfit: 0, moneyIn: 0, moneyOut: 0, purchases: 0, expenses: 0, net: 0 },
      daily: [],
      hourly: [],
      products: [],
      categories: [],
      pairs: [],
      payments: { cash: 0, card: 0 },
      expenseCategories: [],
      inventoryValue: 0,
      generatedAt: "",
    } satisfies AnalyticsDataset;
    expect(analyze(empty, "en")[0].link?.page).toBe("import");
  });
});
