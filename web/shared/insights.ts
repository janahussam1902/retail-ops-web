import type { AnalyticsDataset, Lang, ProductStat, Recommendation } from "./types";

/**
 * Reads the dataset, looks for causes and opportunities, and ranks concrete actions by their
 * estimated monthly value. Runs on any device with no network; Gemini builds on its findings when online.
 */
export function analyze(data: AnalyticsDataset, lang: Lang): Recommendation[] {
  const t = lang === "ar" ? AR : EN;
  const money = (minor: number) => formatMoney(minor, lang);
  const out: Recommendation[] = [];
  const month = 30 / Math.max(data.days, 1);
  const k = data.kpis;
  const p = data.prevKpis;
  const sold = data.products.filter((s) => s.qty > 0);

  if (k.orders === 0 && p.orders === 0) {
    return [
      {
        id: "no-data",
        kind: "growth",
        title: t.noDataTitle,
        why: t.noDataWhy,
        action: t.noDataAction,
        impact: 0,
        confidence: 1,
        priority: 1,
        link: { page: "import" },
      },
    ];
  }

  // 1. trend and what drove it
  const change = p.revenue ? (k.revenue - p.revenue) / p.revenue : 0;
  if (p.revenue > 0 && Math.abs(change) >= 0.08) {
    const movers = data.products
      .map((s) => ({ s, delta: s.revenue - s.prevRevenue }))
      .sort((a, b) => (change < 0 ? a.delta - b.delta : b.delta - a.delta))
      .slice(0, 3)
      .filter((m) => (change < 0 ? m.delta < 0 : m.delta > 0));
    const categories = data.categories
      .map((c) => ({ c, delta: c.revenue - c.prevRevenue }))
      .sort((a, b) => (change < 0 ? a.delta - b.delta : b.delta - a.delta));
    const driver = categories[0];
    const share = driver && k.revenue - p.revenue ? driver.delta / (k.revenue - p.revenue) : 0;
    if (change < 0) {
      const outOfStock = movers.filter((m) => m.s.stock <= 0);
      out.push({
        id: "trend-down",
        kind: "growth",
        title: t.downTitle(pctText(change), driver && share > 0.35 ? driver.c.category : null),
        why: t.downWhy(
          money(p.revenue - k.revenue),
          movers.map((m) => `${m.s.name} (${money(m.delta)})`),
          driver && share > 0.35 ? Math.round(share * 100) : null,
        ),
        action: outOfStock.length
          ? t.downActionRestock(outOfStock.map((m) => m.s.name))
          : t.downActionPromote(movers.map((m) => m.s.name)),
        impact: Math.round((p.revenue - k.revenue) * month * 0.5),
        confidence: 0.7,
        priority: 0,
        link: { page: "dashboard" },
      });
    } else {
      const thin = movers.filter((m) => coverDays(m.s, data.days) < 14);
      out.push({
        id: "trend-up",
        kind: "growth",
        title: t.upTitle(pctText(change)),
        why: t.upWhy(movers.map((m) => `${m.s.name} (+${money(m.delta)})`)),
        action: thin.length ? t.upActionStock(thin.map((m) => m.s.name)) : t.upActionKeep(movers.map((m) => m.s.name)),
        impact: Math.round((k.revenue - p.revenue) * month * 0.3),
        confidence: 0.6,
        priority: 0,
      });
    }
  }

  // 2. best sellers about to run out
  const ranked = [...sold].sort((a, b) => b.revenue - a.revenue);
  const head = ranked.slice(0, Math.max(5, Math.ceil(ranked.length * 0.3)));
  const runningOut = head
    .map((s) => ({ s, cover: coverDays(s, data.days), perDay: s.qty / data.days }))
    .filter((x) => x.s.stock > 0 && x.cover < 7)
    .sort((a, b) => a.cover - b.cover);
  if (runningOut.length) {
    const lost = runningOut.reduce((sum, x) => sum + Math.max(14 - x.cover, 0) * (x.s.revenue / data.days), 0);
    out.push({
      id: "stock-risk",
      kind: "stock",
      title: t.stockTitle(runningOut.length),
      why: t.stockWhy(runningOut.slice(0, 4).map((x) => `${x.s.name}: ${fmtNum(x.s.stock, lang)} / ${fmtNum(x.cover, lang, 1)} ${t.days}`)),
      action: t.stockAction(
        runningOut.slice(0, 4).map((x) => `${x.s.name} ${fmtNum(Math.ceil(Math.max(x.perDay * 21 - x.s.stock, 0)), lang)}`),
      ),
      impact: Math.round(lost * (30 / 14)),
      confidence: 0.8,
      priority: 0,
      link: { page: "purchases" },
    });
  }

  // 3. sold before, empty now
  const periodEnd = Date.parse(`${data.range.to}T23:59:59`);
  const gone = data.products
    .filter((s) => s.stock <= 0 && s.lastSold && (s.revenue > 0 || s.prevRevenue > 0))
    .map((s) => {
      const idle = Math.min((periodEnd - Date.parse(s.lastSold!)) / 86_400_000, data.days);
      // average daily sales while it was on the shelf
      const perDay = s.revenue > 0 ? s.revenue / Math.max(data.days - idle, 1) : s.prevRevenue / data.days;
      return { s, idle, lostPerDay: perDay };
    })
    .filter((x) => x.idle >= 2)
    .sort((a, b) => b.lostPerDay - a.lostPerDay)
    .map((x) => ({ ...x.s, lost: x.lostPerDay * x.idle, lostPerDay: x.lostPerDay }));
  if (gone.length) {
    const lost = gone.reduce((sum, s) => sum + s.lost, 0);
    out.push({
      id: "stock-out",
      kind: "stock",
      title: t.goneTitle(gone.length, gone[0].name),
      why: t.goneWhy(gone.slice(0, 4).map((s) => s.name), money(lost)),
      action: t.goneAction,
      impact: Math.round(gone.reduce((sum, s) => sum + s.lostPerDay, 0) * 30),
      confidence: 0.75,
      priority: 0,
      link: { page: "inventory" },
    });
  }

  // 4. money stuck on the shelf
  const dead = data.products
    .filter((s) => s.stock > 0 && s.qty === 0 && s.cost > 0)
    .map((s) => ({ s, tied: s.stock * s.cost }))
    .sort((a, b) => b.tied - a.tied);
  const tied = dead.reduce((sum, d) => sum + d.tied, 0);
  if (dead.length && tied > Math.max(data.inventoryValue * 0.05, 50_000)) {
    const partner = ranked[0];
    out.push({
      id: "dead-stock",
      kind: "product",
      title: t.deadTitle(money(tied)),
      why: t.deadWhy(dead.length, dead.slice(0, 4).map((d) => `${d.s.name} (${money(d.tied)})`)),
      action: t.deadAction(partner?.name ?? null),
      impact: Math.round(tied * 0.5),
      confidence: 0.6,
      priority: 0,
      link: { page: "inventory" },
    });
  }

  // 5. selling well at a thin margin
  const margins = sold.filter((s) => s.price > 0 && s.cost > 0).map((s) => (s.price - s.cost) / s.price);
  const median = margins.length ? [...margins].sort((a, b) => a - b)[Math.floor(margins.length / 2)] : 0;
  const thin = head
    .filter((s) => s.price > 0 && s.cost > 0)
    .map((s) => ({ s, margin: (s.price - s.cost) / s.price }))
    .filter((x) => x.margin < Math.min(median * 0.6, 0.12))
    .slice(0, 4);
  if (thin.length) {
    const raise = 0.03;
    out.push({
      id: "thin-margin",
      kind: "pricing",
      title: t.marginTitle,
      why: t.marginWhy(thin.map((x) => `${x.s.name} ${pctText(x.margin)}`), pctText(median)),
      action: t.marginAction(pctText(raise)),
      impact: Math.round(thin.reduce((sum, x) => sum + x.s.revenue * raise * 0.9, 0) * month),
      confidence: 0.55,
      priority: 0,
      link: { page: "products" },
    });
  }
  const noCost = sold.filter((s) => s.cost === 0);
  if (noCost.length >= Math.max(3, sold.length * 0.2)) {
    out.push({
      id: "missing-cost",
      kind: "cost",
      title: t.costTitle(noCost.length),
      why: t.costWhy,
      action: t.costAction,
      impact: 0,
      confidence: 1,
      priority: 0,
      link: { page: "import" },
    });
  }

  // 6. bundles from real baskets
  const pair = data.pairs.find((x) => x.lift >= 1.5) ?? data.pairs[0];
  if (pair) {
    const a = data.products.find((s) => s.id === pair.a);
    const b = data.products.find((s) => s.id === pair.b);
    const value = (a?.price ?? 0) + (b?.price ?? 0);
    out.push({
      id: "bundle",
      kind: "bundle",
      title: t.bundleTitle(pair.aName, pair.bName),
      why: t.bundleWhy(fmtNum(pair.together, lang), fmtNum(pair.lift, lang, 1)),
      action: t.bundleAction(money(Math.round(value * 0.95))),
      impact: Math.round((pair.together / data.days) * 30 * 0.25 * value * 0.5),
      confidence: Math.min(0.4 + pair.together / 50, 0.8),
      priority: 0,
      link: { page: "pos" },
    });
  }

  // 7. quiet hours and days
  if (data.hourly.length) {
    const byHour = new Map<number, { revenue: number; orders: number }>();
    const byDay = new Map<number, number>();
    for (const c of data.hourly) {
      const h = byHour.get(c.hour) ?? { revenue: 0, orders: 0 };
      h.revenue += c.revenue;
      h.orders += c.orders;
      byHour.set(c.hour, h);
      byDay.set(c.weekday, (byDay.get(c.weekday) ?? 0) + c.revenue);
    }
    const open = [...byHour.entries()].filter(([, v]) => v.orders >= Math.max(2, data.days * 0.1)).sort((x, y) => x[0] - y[0]);
    if (open.length >= 5) {
      const avg = open.reduce((s, [, v]) => s + v.revenue, 0) / open.length;
      const peak = [...open].sort((x, y) => y[1].revenue - x[1].revenue)[0];
      const quiet = open.filter(([, v]) => v.revenue < avg * 0.55);
      if (quiet.length) {
        const gain = quiet.reduce((s, [, v]) => s + v.revenue, 0) * 0.15 * month;
        out.push({
          id: "quiet-hours",
          kind: "timing",
          title: t.quietTitle(list(quiet.map(([h]) => hourLabel(h, lang)), lang)),
          why: t.quietWhy(hourLabel(peak[0], lang), pctText(1 - quiet[0][1].revenue / Math.max(avg, 1))),
          action: t.quietAction(ranked.find((s) => s.price > s.cost * 1.3)?.name ?? null),
          impact: Math.round(gain),
          confidence: 0.45,
          priority: 0,
          link: { page: "dashboard" },
        });
      }
    }
    if (data.days >= 14 && byDay.size >= 5) {
      const dayAvg = [...byDay.values()].reduce((s, v) => s + v, 0) / byDay.size;
      const [weakDay, weakValue] = [...byDay.entries()].sort((x, y) => x[1] - y[1])[0];
      if (weakValue < dayAvg * 0.7) {
        out.push({
          id: "weak-day",
          kind: "timing",
          title: t.dayTitle(weekdayName(weakDay, lang)),
          why: t.dayWhy(pctText(1 - weakValue / dayAvg)),
          action: t.dayAction,
          impact: Math.round((dayAvg - weakValue) * 0.3 * (30 / data.days)),
          confidence: 0.4,
          priority: 0,
        });
      }
    }
  }

  // 8. basket size
  const perOrder = k.orders ? k.items / k.orders : 0;
  if (k.orders >= 20 && perOrder < 2.5) {
    const addOn = [...sold]
      .filter((s) => s.price > 0 && s.price <= k.avgTicket * 0.25 && s.price > s.cost)
      .sort((a, b) => b.qty - a.qty)[0];
    out.push({
      id: "basket",
      kind: "customer",
      title: t.basketTitle(fmtNum(perOrder, lang, 1)),
      why: t.basketWhy(money(k.avgTicket)),
      action: t.basketAction(addOn?.name ?? null),
      impact: Math.round(k.orders * month * 0.15 * (addOn?.price ?? k.avgTicket * 0.1)),
      confidence: 0.5,
      priority: 0,
      link: { page: "pos" },
    });
  }

  // 9. spending
  if (p.expenses > 0 && k.expenses > p.expenses * 1.2 && k.expenses - p.expenses > 50_000) {
    const top = data.expenseCategories[0];
    out.push({
      id: "expenses",
      kind: "cost",
      title: t.expenseTitle(pctText((k.expenses - p.expenses) / p.expenses)),
      why: t.expenseWhy(top ? `${top.category} ${money(top.amount)}` : ""),
      action: t.expenseAction,
      impact: Math.round((k.expenses - p.expenses) * month * 0.5),
      confidence: 0.6,
      priority: 0,
      link: { page: "money" },
    });
  }
  if (k.moneyOut > k.moneyIn && k.moneyIn > 0) {
    out.push({
      id: "cash-negative",
      kind: "cost",
      title: t.negativeTitle(money(k.moneyOut - k.moneyIn)),
      why: t.negativeWhy(money(k.purchases), money(k.expenses), money(k.moneyIn)),
      action: t.negativeAction,
      impact: 0,
      confidence: 0.7,
      priority: 0,
      link: { page: "money" },
    });
  }

  // 10. a category on the rise
  const rising = data.categories.filter((c) => c.prevRevenue > 0 && c.revenue > c.prevRevenue * 1.25 && c.revenue > k.revenue * 0.08)[0];
  if (rising) {
    out.push({
      id: "category-rise",
      kind: "growth",
      title: t.riseTitle(rising.category, pctText((rising.revenue - rising.prevRevenue) / rising.prevRevenue)),
      why: t.riseWhy(money(rising.revenue)),
      action: t.riseAction,
      impact: Math.round((rising.revenue - rising.prevRevenue) * month * 0.3),
      confidence: 0.45,
      priority: 0,
      link: { page: "products", params: { search: rising.category } },
    });
  }

  return out
    .map((r) => ({ ...r, priority: r.impact * r.confidence + (r.kind === "stock" ? 1 : 0) }))
    .sort((a, b) => b.priority - a.priority);
}

export function coverDays(s: ProductStat, days: number): number {
  const perDay = s.qty / Math.max(days, 1);
  return perDay > 0 ? Math.max(s.stock, 0) / perDay : Infinity;
}

/** The dataset trimmed to what an LLM needs; money in EGP. */
export function compactDataset(d: AnalyticsDataset) {
  const egp = (m: number) => Math.round(m) / 100;
  const kp = (k: AnalyticsDataset["kpis"]) => ({
    revenue: egp(k.revenue),
    orders: k.orders,
    items: k.items,
    avg_ticket: egp(k.avgTicket),
    gross_profit: egp(k.grossProfit),
    purchases: egp(k.purchases),
    expenses: egp(k.expenses),
    net: egp(k.net),
  });
  const product = (s: ProductStat) => ({
    name: s.name,
    category: s.category,
    qty: s.qty,
    revenue: egp(s.revenue),
    profit: egp(s.profit),
    prev_revenue: egp(s.prevRevenue),
    price: egp(s.price),
    cost: egp(s.cost),
    stock: s.stock,
    days_of_cover: Number.isFinite(coverDays(s, d.days)) ? Math.round(coverDays(s, d.days)) : null,
  });
  const byHour = new Map<number, number>();
  const byDay = new Map<number, number>();
  for (const c of d.hourly) {
    byHour.set(c.hour, (byHour.get(c.hour) ?? 0) + c.revenue);
    byDay.set(c.weekday, (byDay.get(c.weekday) ?? 0) + c.revenue);
  }
  const decliners = [...d.products].sort((a, b) => a.revenue - a.prevRevenue - (b.revenue - b.prevRevenue)).slice(0, 10);
  const dead = d.products.filter((s) => s.stock > 0 && s.qty === 0).sort((a, b) => b.stock * b.cost - a.stock * a.cost).slice(0, 10);
  return {
    period: d.range,
    previous_period: d.previous,
    days: d.days,
    currency: "EGP",
    current: kp(d.kpis),
    previous: kp(d.prevKpis),
    inventory_value: egp(d.inventoryValue),
    top_products: d.products.slice(0, 30).map(product),
    biggest_decliners: decliners.map(product),
    not_selling: dead.map(product),
    categories: d.categories.map((c) => ({ category: c.category, revenue: egp(c.revenue), profit: egp(c.profit), prev_revenue: egp(c.prevRevenue) })),
    bought_together: d.pairs.map((p) => ({ a: p.aName, b: p.bName, baskets: p.together, lift: Math.round(p.lift * 10) / 10 })),
    revenue_by_hour: Object.fromEntries([...byHour].sort((a, b) => a[0] - b[0]).map(([h, v]) => [`${h}:00`, egp(v)])),
    revenue_by_weekday: Object.fromEntries(
      [...byDay].map(([w, v]) => [["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][w], egp(v)]),
    ),
    payments: { cash: egp(d.payments.cash), card: egp(d.payments.card) },
    expenses_by_category: d.expenseCategories.map((e) => ({ category: e.category, amount: egp(e.amount) })),
  };
}

// formatting shared by the engine and the screens

export function formatMoney(minor: number, lang: Lang, compact = false): string {
  const value = minor / 100;
  const opts: Intl.NumberFormatOptions = compact
    ? { notation: "compact", maximumFractionDigits: 1 }
    : { maximumFractionDigits: Math.abs(value) >= 1000 ? 0 : 2, minimumFractionDigits: 0 };
  const n = new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-EG", opts).format(value);
  return lang === "ar" ? `${n} ج.م` : `EGP ${n}`;
}

export function fmtNum(value: number, lang: Lang, digits = 0): string {
  return new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: digits }).format(value);
}

function pctText(ratio: number): string {
  return `${Math.round(Math.abs(ratio) * 100)}%`;
}

function hourLabel(hour: number, lang: Lang): string {
  const h12 = hour % 12 || 12;
  if (lang === "ar") return `${h12} ${hour < 12 ? "ص" : "م"}`;
  return `${h12} ${hour < 12 ? "am" : "pm"}`;
}

export function weekdayName(day: number, lang: Lang): string {
  const ar = ["الأحد", "الاتنين", "التلات", "الأربع", "الخميس", "الجمعة", "السبت"];
  const en = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  return (lang === "ar" ? ar : en)[day];
}

const list = (items: string[], lang: Lang) => items.join(lang === "ar" ? "، " : ", ");

const EN = {
  days: "days",
  noDataTitle: "Add your sales to get recommendations",
  noDataWhy: "There are no sales in this period or the one before it, so there is nothing to compare yet.",
  noDataAction: "Import past sales from Excel, or start selling from the point of sale. Insights appear after the first few days.",
  downTitle: (pct: string, category: string | null) => `Sales are down ${pct}${category ? `, mostly in ${category}` : ""}`,
  downWhy: (lost: string, items: string[], share: number | null) =>
    `You sold ${lost} less than the previous period.${share ? ` That category explains ${share}% of the drop.` : ""}${items.length ? ` Biggest drops: ${list(items, "en")}.` : ""}`,
  downActionRestock: (items: string[]) => `${list(items, "en")} ran out of stock. Reorder them today; empty shelves are the main cause.`,
  downActionPromote: (items: string[]) =>
    `Check the price and shelf position of ${list(items, "en") || "the top sellers"} against competitors, and run a one-week offer on them.`,
  upTitle: (pct: string) => `Sales are up ${pct}`,
  upWhy: (items: string[]) => `Growth came mainly from ${list(items, "en") || "several products"}.`,
  upActionStock: (items: string[]) => `${list(items, "en")} have under two weeks of stock at this pace. Reorder now to keep the growth.`,
  upActionKeep: (items: string[]) => `Keep ${list(items, "en")} visible at the entrance and the till, and keep their stock above two weeks.`,
  stockTitle: (n: number) => (n === 1 ? "A best seller will run out within a week" : `${n} best sellers will run out within a week`),
  stockWhy: (items: string[]) => `At the current pace (stock / days left): ${list(items, "en")}.`,
  stockAction: (items: string[]) => `Order enough for three weeks: ${list(items, "en")}.`,
  goneTitle: (n: number, first: string) => (n === 1 ? `${first} sold well and is now out of stock` : `${n} products that used to sell are out of stock`),
  goneWhy: (items: string[], lost: string) => `${list(items, "en")} sold well last period and have no stock now; about ${lost} of sales went missing.`,
  goneAction: "Restock them, and set a minimum stock on each so the system warns you before it happens again.",
  deadTitle: (amount: string) => `${amount} is sitting in stock that has not sold`,
  deadWhy: (n: number, items: string[]) => `${n} products had no sales in this period: ${list(items, "en")}.`,
  deadAction: (partner: string | null) =>
    `Free the cash: bundle them with ${partner ?? "a best seller"} or mark them down 15–20%, and stop reordering them.`,
  marginTitle: "Best sellers with a thin margin",
  marginWhy: (items: string[], median: string) => `${list(items, "en")}; your typical margin is ${median}.`,
  marginAction: (raise: string) =>
    `They sell fast, so a small rise is rarely noticed. Test +${raise} for two weeks, or negotiate a better cost with the supplier.`,
  costTitle: (n: number) => `${n} selling products have no cost`,
  costWhy: "Without a cost, profit and margin figures are overstated and pricing advice is less reliable.",
  costAction: "Add the cost on the products screen or import it from Excel; purchases also update it automatically.",
  bundleTitle: (a: string, b: string) => `Customers buy ${a} with ${b}`,
  bundleWhy: (n: string, lift: string) => `They appeared together in ${n} baskets, ${lift}× more often than chance.`,
  bundleAction: (price: string) => `Shelve them side by side and offer both for ${price} (5% off) to turn single buyers into pair buyers.`,
  quietTitle: (hours: string) => `Quiet hours: ${hours}`,
  quietWhy: (peak: string, gap: string) => `These hours bring in ${gap} less than an average hour; your peak is ${peak}.`,
  quietAction: (item: string | null) =>
    `Run a time-limited offer in these hours${item ? `, e.g. on ${item}` : ""}, and use them for restocking and shelf work.`,
  dayTitle: (day: string) => `${day} is your weakest day`,
  dayWhy: (gap: string) => `It brings in ${gap} less than an average day.`,
  dayAction: "Give that day its own offer or a social media post the evening before.",
  basketTitle: (n: string) => `Customers buy ${n} items per receipt`,
  basketWhy: (avg: string) => `The average receipt is ${avg}. Adding one more item to a few receipts lifts sales without new customers.`,
  basketAction: (item: string | null) => `Suggest an add-on at the till${item ? ` such as ${item}` : ""}, and place cheap add-ons next to the cashier.`,
  expenseTitle: (pct: string) => `Expenses rose ${pct}`,
  expenseWhy: (top: string) => (top ? `Largest item: ${top}.` : ""),
  expenseAction: "Review the largest expense items for this period and agree a monthly ceiling for each.",
  negativeTitle: (gap: string) => `More money went out than came in (${gap})`,
  negativeWhy: (purchases: string, expenses: string, income: string) => `Purchases ${purchases} and expenses ${expenses} against sales of ${income}.`,
  negativeAction: "If the purchases are stock for the coming weeks this is fine; otherwise slow reorders of slow products.",
  riseTitle: (category: string, pct: string) => `${category} is growing fast (+${pct})`,
  riseWhy: (amount: string) => `It made ${amount} in this period.`,
  riseAction: "Widen the range in this category and give it more shelf space while demand is up.",
};

const AR: typeof EN = {
  days: "يوم",
  noDataTitle: "ضيف مبيعاتك عشان التوصيات تظهر",
  noDataWhy: "مفيش مبيعات في الفترة دي ولا اللي قبلها، فمفيش حاجة نقارن بيها لسه.",
  noDataAction: "ارفع مبيعات قديمة من Excel أو ابدأ البيع من الكاشير، والتحليل هيظهر بعد كام يوم.",
  downTitle: (pct, category) => `المبيعات نزلت ${pct}${category ? ` وأغلبها من ${category}` : ""}`,
  downWhy: (lost, items, share) =>
    `بعت أقل من الفترة اللي فاتت بـ ${lost}.${share ? ` القسم ده لوحده مسؤول عن ${share}% من النزول.` : ""}${items.length ? ` أكبر نزول في: ${list(items, "ar")}.` : ""}`,
  downActionRestock: (items) => `${list(items, "ar")} خلصوا من المخزن. اطلبهم النهارده، الرفوف الفاضية هي السبب الأساسي.`,
  downActionPromote: (items) =>
    `راجع سعر ومكان ${list(items, "ar") || "الأصناف الأكثر مبيعًا"} مقارنة بالمنافسين، واعمل عليهم عرض أسبوع.`,
  upTitle: (pct) => `المبيعات طالعة ${pct}`,
  upWhy: (items) => `الزيادة جاية أساسًا من ${list(items, "ar") || "أكتر من صنف"}.`,
  upActionStock: (items) => `${list(items, "ar")} مخزونهم أقل من أسبوعين بالمعدل ده. اطلب دلوقتي عشان الزيادة تكمل.`,
  upActionKeep: (items) => `خلي ${list(items, "ar")} قدام عند المدخل والكاشير، وحافظ على مخزون أكتر من أسبوعين.`,
  stockTitle: (n) => (n === 1 ? "صنف من الأكثر مبيعًا هيخلص خلال أسبوع" : `${n} من أكتر الأصناف مبيعًا هيخلصوا خلال أسبوع`),
  stockWhy: (items) => `بالمعدل الحالي (المخزون / الأيام الباقية): ${list(items, "ar")}.`,
  stockAction: (items) => `اطلب كمية تكفي 3 أسابيع: ${list(items, "ar")}.`,
  goneTitle: (n, first) => (n === 1 ? `${first} كان بيتباع كويس وخلص` : `${n} أصناف كانت بتتباع وخلصت`),
  goneWhy: (items, lost) => `${list(items, "ar")} كانوا بيتباعوا كويس الفترة اللي فاتت ومخزونهم صفر دلوقتي، وده ضيّع حوالي ${lost}.`,
  goneAction: "اطلبهم تاني، وحط حد أدنى للمخزون لكل صنف عشان السيستم ينبهك قبلها.",
  deadTitle: (amount) => `${amount} واقفين في بضاعة مش بتتباع`,
  deadWhy: (n, items) => `${n} صنف متباعش منهم ولا حتة في الفترة دي: ${list(items, "ar")}.`,
  deadAction: (partner) => `حرّر الفلوس دي: اعملهم باكدج مع ${partner ?? "صنف بيتباع كتير"} أو خصم 15–20%، ووقف طلبهم.`,
  marginTitle: "أصناف بتتباع كتير بس مكسبها قليل",
  marginWhy: (items, median) => `${list(items, "ar")}، ومتوسط هامشك العادي ${median}.`,
  marginAction: (raise) => `بيتباعوا بسرعة فزيادة صغيرة نادرًا حد بياخد باله منها. جرّب +${raise} لمدة أسبوعين، أو فاوض المورد على تكلفة أقل.`,
  costTitle: (n) => `${n} صنف بيتباع ومن غير تكلفة`,
  costWhy: "من غير التكلفة الربح والهامش بيطلعوا أعلى من الحقيقة، ونصايح التسعير بتبقى أضعف.",
  costAction: "ضيف التكلفة من شاشة الأصناف أو ارفعها من Excel، والمشتريات بتحدثها لوحدها.",
  bundleTitle: (a, b) => `الزباين بيشتروا ${a} مع ${b}`,
  bundleWhy: (n, lift) => `اتشالوا مع بعض في ${n} فاتورة، أكتر من الصدفة بـ ${lift} مرة.`,
  bundleAction: (price) => `حطهم جنب بعض واعرضهم الاتنين بـ ${price} (خصم 5%) عشان اللي بيشتري واحد ياخد التاني.`,
  quietTitle: (hours) => `ساعات هادية: ${hours}`,
  quietWhy: (peak, gap) => `الساعات دي بتجيب أقل من الساعة العادية بـ ${gap}، وذروتك الساعة ${peak}.`,
  quietAction: (item) => `اعمل عرض محدود بالوقت في الساعات دي${item ? ` مثلًا على ${item}` : ""}، واستغلها في الترصيص وتظبيط الرفوف.`,
  dayTitle: (day) => `يوم ${day} أضعف يوم عندك`,
  dayWhy: (gap) => `بيجيب أقل من اليوم العادي بـ ${gap}.`,
  dayAction: "اعمل لليوم ده عرض مخصوص أو بوست على السوشيال الليلة اللي قبله.",
  basketTitle: (n) => `الزبون بيشتري ${n} صنف في الفاتورة`,
  basketWhy: (avg) => `متوسط الفاتورة ${avg}. صنف زيادة في جزء من الفواتير بيرفع المبيعات من غير زباين جداد.`,
  basketAction: (item) => `اقترح صنف إضافي عند الكاشير${item ? ` زي ${item}` : ""}، وحط الحاجات الرخيصة جنب الكاشير.`,
  expenseTitle: (pct) => `المصروفات زادت ${pct}`,
  expenseWhy: (top) => (top ? `أكبر بند: ${top}.` : ""),
  expenseAction: "راجع أكبر بنود المصروفات في الفترة دي وحدد سقف شهري لكل بند.",
  negativeTitle: (gap) => `اللي خرج أكتر من اللي دخل (${gap})`,
  negativeWhy: (purchases, expenses, income) => `مشتريات ${purchases} ومصروفات ${expenses} قصاد مبيعات ${income}.`,
  negativeAction: "لو المشتريات دي بضاعة للأسابيع الجاية يبقى تمام، غير كده خفف طلب الأصناف البطيئة.",
  riseTitle: (category, pct) => `قسم ${category} طالع بسرعة (+${pct})`,
  riseWhy: (amount) => `جاب ${amount} في الفترة دي.`,
  riseAction: "زوّد الأصناف في القسم ده وإديله مساحة أكبر على الرف طول ما الطلب عالي.",
};
