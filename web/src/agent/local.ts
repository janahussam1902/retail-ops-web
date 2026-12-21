import type { AgentAction, AgentBlock, AgentReply, AnalyticsDataset, Backend, DateRange, Lang, PageId } from "../../shared/types";
import { analyze, coverDays, fmtNum, formatMoney, weekdayName } from "../../shared/insights";
import { normalize, phraseScore, tokens } from "../../shared/text";
import { rankProducts } from "../../shared/search";
import { addDays, day, presetRange } from "../app/dates";

/**
 * The on-device assistant. It understands what the user wants from short, misspelled,
 * mixed Arabic/English messages by fuzzy-matching intent phrases, then answers from the
 * same data the screens use. No network needed.
 */

type IntentId =
  | "navigate"
  | "sales"
  | "top"
  | "worst"
  | "product"
  | "stock"
  | "money"
  | "advice"
  | "hours"
  | "cart"
  | "appearance"
  | "together"
  | "categories"
  | "greeting"
  | "help";

const INTENTS: Record<IntentId, string[]> = {
  navigate: ["افتح", "افتحلي", "وديني", "روح", "روح علي", "اعرض", "اظهر", "ورني", "وريني", "شاشه", "صفحه", "open", "go to", "show me", "take me"],
  sales: ["مبيعات", "المبيعات", "بعت", "بعنا", "بيع", "ايراد", "الايراد", "دخل المحل", "فواتير", "عامله ايه", "عامل ايه", "ماشيه ازاي", "sales", "revenue", "sold", "turnover", "receipts", "how are we doing"],
  top: ["اكتر صنف", "الاكثر مبيعا", "اكتر حاجه بتتباع", "افضل", "احسن", "اعلي", "اكتر", "top", "best", "best selling", "most sold"],
  worst: ["اقل", "اوحش", "اضعف", "مش بيتباع", "واقف", "راكد", "worst", "least", "slow", "not selling", "dead stock"],
  product: ["سعر", "بكام", "كام سعر", "تمن", "رصيد", "فاضل", "فاضل كام", "عندي كام", "مخزون", "price", "cost of", "how much", "how many", "stock of"],
  stock: ["هيخلص", "هيخلصو", "خلصان", "خلص", "نواقص", "ناقص", "المخزون", "قليل", "تحت الحد", "اطلب", "low stock", "running out", "out of stock", "reorder", "inventory"],
  money: ["الداخل", "الخارج", "دخل", "خرج", "اللي دخل", "اللي خرج", "صافي", "الصافي", "ربح", "مكسب", "كسبت", "مصروفات", "مصاريف", "فلوس", "profit", "money", "expenses", "cash flow", "net", "margin"],
  advice: ["ازاي", "ازود", "اعمل ايه", "نصيحه", "انصحني", "اقتراح", "اقترح", "حلل", "تحليل", "تزود", "اكبر", "how to", "increase", "improve", "advice", "recommend", "suggest", "what should", "grow", "insights"],
  hours: ["زحمه", "ساعات", "الساعه", "امتي", "وقت", "ذروه", "ايام", "peak", "busy", "hours", "when", "weekday"],
  cart: ["ضيف", "ضيفلي", "حط", "زود", "اضف", "بيع", "فاتوره", "سله", "add", "sell", "put", "cart"],
  appearance: ["دارك", "غامق", "ليلي", "فاتح", "لايت", "نهاري", "انجليزي", "انجلش", "عربي", "dark", "light", "english", "arabic", "theme", "mode"],
  together: ["مع بعض", "بيتشالو مع", "باكدج", "عرض مشترك", "together", "bundle", "pairs", "combo"],
  categories: ["اقسام", "الاقسام", "قسم", "فئات", "categories", "category", "departments"],
  greeting: ["اهلا", "مرحبا", "هاي", "السلام عليكم", "صباح الخير", "مساء الخير", "hello", "hi", "hey", "good morning"],
  help: ["تعرف تعمل ايه", "بتعمل ايه", "مساعده", "ساعدني", "help", "what can you do"],
};

const PAGES: Record<PageId, string[]> = {
  dashboard: ["الرئيسيه", "الداشبورد", "داش بورد", "لوحه", "الهوم", "dashboard", "home", "overview"],
  pos: ["الكاشير", "كاشير", "البيع", "نقطه البيع", "فاتوره جديده", "pos", "point of sale", "cashier", "till", "checkout"],
  products: ["الاصناف", "اصناف", "المنتجات", "منتجات", "الاسعار", "products", "items", "catalog", "prices"],
  inventory: ["المخزون", "مخزن", "المخزن", "الجرد", "inventory", "stock", "warehouse"],
  purchases: ["المشتريات", "مشتريات", "الموردين", "استلام", "purchases", "suppliers", "receive", "orders"],
  money: ["الداخل والخارج", "الحسابات", "المصروفات", "مصروفات", "الفلوس", "الخزنه", "money", "expenses", "cash", "accounts"],
  insights: ["التحليلات", "تحليلات", "التوصيات", "الذكاء", "insights", "analysis", "recommendations", "ai"],
  import: ["رفع", "ارفع", "اكسل", "excel", "import", "upload", "شيت"],
  settings: ["الاعدادات", "اعدادات", "الضبط", "settings", "preferences", "options"],
};

const TIME: { words: string[]; range: (today: string) => DateRange }[] = [
  { words: ["النهارده", "انهارده", "النهاردا", "اليوم", "today"], range: (t) => ({ from: t, to: t }) },
  { words: ["امبارح", "امس", "البارح", "yesterday"], range: (t) => ({ from: addDays(t, -1), to: addDays(t, -1) }) },
  { words: ["الاسبوع ده", "الاسبوع دا", "هذا الاسبوع", "this week"], range: (t) => ({ from: weekStart(t), to: t }) },
  {
    words: ["الاسبوع اللي فات", "الاسبوع الماضي", "الاسبوع اللي قبله", "last week"],
    range: (t) => ({ from: addDays(weekStart(t), -7), to: addDays(weekStart(t), -1) }),
  },
  { words: ["الشهر ده", "الشهر دا", "هذا الشهر", "this month"], range: () => presetRange("month") },
  { words: ["الشهر اللي فات", "الشهر الماضي", "last month"], range: () => presetRange("lastMonth") },
  {
    words: ["السنه دي", "السنه ده", "هذه السنه", "this year"],
    range: (t) => ({ from: `${t.slice(0, 4)}-01-01`, to: t }),
  },
];

const NUMBER_WORDS: Record<string, number> = {
  واحد: 1, واحده: 1, اتنين: 2, اثنين: 2, تلاته: 3, ثلاثه: 3, اربعه: 4, خمسه: 5, سته: 6, سبعه: 7, تمانيه: 8, ثمانيه: 8, تسعه: 9, عشره: 10, دسته: 12,
  one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, dozen: 12,
};

// words that carry no meaning for product lookup
const FILLER = new Set(
  "ال في من علي عن لي ليا انا انت هو ده دي دا كام ايه اي و يا لو سمحت ممكن عايز عاوز عايزه محتاج بتاع بتاعه بكام قد عندي فيه هل the a an of for me my please is are what how much many in to and with".split(" "),
);

function weekStart(today: string): string {
  const [y, m, d] = today.split("-").map(Number);
  const date = new Date(y, m - 1, d);
  const back = (date.getDay() + 1) % 7; // weeks start on Saturday
  return addDays(today, -back);
}

interface Parsed {
  words: string[];
  scores: Record<IntentId, number>;
  page: PageId | null;
  range: DateRange | null;
  qty: number | null;
  rest: string;
}

export function parse(message: string): Parsed {
  const words = tokens(message);
  const text = words.join(" ");
  const scores = {} as Record<IntentId, number>;
  const used = new Set<number>();
  for (const id of Object.keys(INTENTS) as IntentId[]) {
    let best = 0;
    for (const phrase of INTENTS[id]) {
      const p = normalize(phrase);
      const s = phraseScore(p, words) * (p.includes(" ") ? 1.08 : 1);
      if (s > best) best = s;
    }
    scores[id] = best;
  }

  let page: PageId | null = null;
  let pageScore = 0;
  for (const id of Object.keys(PAGES) as PageId[]) {
    for (const phrase of PAGES[id]) {
      const s = phraseScore(normalize(phrase), words);
      if (s > pageScore) {
        pageScore = s;
        page = id;
      }
    }
  }
  if (pageScore < 0.8) page = null;

  let range: DateRange | null = null;
  const today = day(new Date());
  let timeScore = 0;
  for (const entry of TIME) {
    for (const phrase of entry.words) {
      const s = phraseScore(normalize(phrase), words);
      if (s > timeScore && s >= 0.84) {
        timeScore = s;
        range = entry.range(today);
      }
    }
  }
  const lastN = /(?:اخر|آخر|last|past)\s+(\d+)\s*(?:يوم|ايام|days?)/.exec(text);
  if (lastN) range = { from: addDays(today, -(Number(lastN[1]) - 1)), to: today };
  else if (/(?:اخر|last)\s+(?:اسبوع|week)/.test(text)) range = { from: addDays(today, -6), to: today };
  else if (/(?:اخر|last)\s+(?:شهر|month)/.test(text) && !range) range = { from: addDays(today, -29), to: today };

  let qty: number | null = null;
  words.forEach((w, i) => {
    if (/^\d+(\.\d+)?$/.test(w) && !(lastN && w === lastN[1])) {
      qty = Number(w);
      used.add(i);
    } else if (NUMBER_WORDS[w] !== undefined) {
      qty = NUMBER_WORDS[w];
      used.add(i);
    }
  });

  // what is left after removing intent, page, time and filler words is probably a product
  const keywords = [
    ...Object.values(INTENTS).flat(),
    ...Object.values(PAGES).flat(),
    ...TIME.flatMap((x) => x.words),
  ].flatMap((p) => normalize(p).split(" "));
  const rest = words
    .filter((w, i) => {
      if (used.has(i) || FILLER.has(w) || w.length < 2) return false;
      return !keywords.some((k) => k.length > 2 && phraseScore(k, [w]) >= 0.86);
    })
    .join(" ");

  return { words, scores, page, range, qty, rest };
}

export interface LocalContext {
  backend: Backend;
  lang: Lang;
  range: DateRange;
}

export async function localReply(message: string, ctx: LocalContext): Promise<AgentReply> {
  const { lang } = ctx;
  const p = parse(message);
  const s = p.scores;
  const reply = (text: string, actions: AgentAction[] = [], blocks: AgentBlock[] = []): AgentReply => ({ text, actions, blocks, source: "local" });
  const ar = lang === "ar";
  const money = (m: number) => formatMoney(m, lang);
  const num = (n: number, d = 0) => fmtNum(n, lang, d);
  const range = p.range ?? ctx.range;
  const label = rangeLabel(range, lang);

  const ranked = (Object.entries(s) as [IntentId, number][]).sort((a, b) => b[1] - a[1]);
  const [top, topScore] = ranked[0];

  // appearance commands
  if (s.appearance >= 0.85) {
    const n = normalize(message);
    const actions: AgentAction[] = [];
    if (/دارك|غامق|ليلي|dark/.test(n)) actions.push({ type: "set_theme", mode: "dark" });
    else if (/فاتح|لايت|نهاري|light/.test(n)) actions.push({ type: "set_theme", mode: "light" });
    if (/انجليزي|انجلش|english/.test(n)) actions.push({ type: "set_language", lang: "en" });
    else if (/عربي|arabic/.test(n)) actions.push({ type: "set_language", lang: "ar" });
    if (actions.length) return reply(ar ? "تمام، غيّرتها." : "Done.", actions);
  }

  // add to cart: needs a product
  if (s.cart >= 0.85 && p.rest) {
    const [product] = rankProducts(await ctx.backend.products.list(), p.rest);
    if (product) {
      const qty = p.qty ?? 1;
      return reply(
        ar ? `ضفت ${num(qty)} × ${product.name} للفاتورة.` : `Added ${num(qty)} × ${product.name} to the sale.`,
        [{ type: "navigate", page: "pos" }, { type: "add_to_cart", productId: product.id, qty }],
      );
    }
  }

  // open a screen
  const wantsOpen = s.navigate >= 0.85 || (p.page && p.words.length <= 2 && topScore < 0.95);
  if (wantsOpen && p.page) {
    const params = p.rest && (p.page === "products" || p.page === "inventory") ? { search: p.rest } : undefined;
    const names = ar ? PAGE_NAMES_AR : PAGE_NAMES_EN;
    return reply(ar ? `فتحتلك ${names[p.page]}.` : `Opened ${names[p.page]}.`, [{ type: "navigate", page: p.page, params }]);
  }

  // a question about one product
  if ((s.product >= 0.85 || (topScore < 0.8 && p.rest)) && p.rest) {
    const matches = rankProducts(await ctx.backend.products.list(), p.rest, 5);
    if (matches.length) {
      const [product] = matches;
      const data = await dataset(ctx.backend, range);
      const stat = data.products.find((x) => x.id === product.id);
      const cover = stat ? coverDays(stat, data.days) : Infinity;
      const margin = product.price ? Math.round(((product.price - product.cost) / product.price) * 100) : 0;
      const lines = ar
        ? [
            `${product.name}: السعر ${money(product.price)}، والتكلفة ${money(product.cost)} (هامش ${num(margin)}%).`,
            `المخزون ${num(product.stock, 2)}${product.minStock ? ` والحد الأدنى ${num(product.minStock)}` : ""}${Number.isFinite(cover) ? `، يكفي حوالي ${num(cover)} يوم` : ""}.`,
            stat && stat.qty ? `اتباع منه ${num(stat.qty, 2)} بـ ${money(stat.revenue)} في ${label}.` : `متباعش منه حاجة في ${label}.`,
          ]
        : [
            `${product.name}: price ${money(product.price)}, cost ${money(product.cost)} (${num(margin)}% margin).`,
            `Stock ${num(product.stock, 2)}${product.minStock ? `, minimum ${num(product.minStock)}` : ""}${Number.isFinite(cover) ? `, about ${num(cover)} days left` : ""}.`,
            stat && stat.qty ? `Sold ${num(stat.qty, 2)} for ${money(stat.revenue)} ${label}.` : `No sales ${label}.`,
          ];
      const others = matches.slice(1);
      const blocks: AgentBlock[] = others.length
        ? [{ kind: "table", title: ar ? "أصناف قريبة" : "Similar", columns: ["name", "price", "stock"], rows: others.map((x) => [x.name, money(x.price), num(x.stock)]) }]
        : [];
      return reply(lines.join("\n"), [], blocks);
    }
    if (topScore < 0.8) {
      return reply(ar ? `ملقتش صنف قريب من "${p.rest}". جرّب اسم تاني أو الباركود.` : `I couldn't find a product like "${p.rest}". Try another name or the barcode.`);
    }
  }

  if (top === "greeting" && topScore >= 0.9 && p.words.length <= 3) {
    return reply(ar ? "أهلًا! تحب أعرفلك المبيعات ولا أفتحلك حاجة؟" : "Hi! Want a sales update, or should I open something?");
  }
  if (top === "help" && topScore >= 0.85) {
    return reply(
      ar
        ? "أقدر أقولك المبيعات والأرباح والداخل والخارج لأي فترة، الأصناف الأكثر والأقل مبيعًا، سعر ومخزون أي صنف، اللي هيخلص، الساعات الزحمة، وأفتحلك أي شاشة أو أضيف أصناف للفاتورة. ولما يبقى فيه نت بحلل أعمق بـ Gemini."
        : "I can give you sales, profit and money in/out for any period, best and worst sellers, the price and stock of any product, what is running out, busy hours, open any screen, and add items to the sale. With internet I go deeper using Gemini.",
    );
  }

  const data = await dataset(ctx.backend, range);
  const k = data.kpis;
  const pk = data.prevKpis;
  const change = (now: number, before: number) => (before ? Math.round(((now - before) / before) * 100) : null);

  if (s.advice >= 0.85 && s.advice >= s.sales) {
    const recs = analyze(data, lang).slice(0, 4);
    const text = recs.length
      ? (ar ? `دي أهم حاجات تعملها بناءً على ${label}:\n` : `The most valuable moves based on ${label}:\n`) +
        recs.map((r) => `- ${r.title}: ${r.action}`).join("\n")
      : ar
        ? "مفيش بيانات كفاية لسه للتحليل."
        : "There isn't enough data to analyse yet.";
    return reply(text, [{ type: "navigate", page: "insights" }]);
  }

  if (s.stock >= 0.85 && s.stock >= s.sales) {
    const low = data.products
      .map((x) => ({ x, cover: coverDays(x, data.days) }))
      .filter(({ x, cover }) => x.stock <= 0 || cover < 7 || (x.minStock > 0 && x.stock <= x.minStock))
      .sort((a, b) => a.cover - b.cover)
      .slice(0, 10);
    if (!low.length) return reply(ar ? "مفيش أصناف قربت تخلص دلوقتي." : "Nothing is running low right now.");
    return reply(
      ar ? `فيه ${num(low.length)} أصناف محتاجة طلب:` : `${num(low.length)} products need reordering:`,
      [{ type: "navigate", page: "inventory", params: { filter: "low" } }],
      [{ kind: "table", columns: ["name", "stock", "days"], rows: low.map(({ x, cover }) => [x.name, num(x.stock), Number.isFinite(cover) ? num(cover, 1) : "—"]) }],
    );
  }

  if ((s.top >= 0.85 || s.worst >= 0.85) && s.money < 0.9) {
    const worst = s.worst > s.top;
    const list = [...data.products]
      .filter((x) => (worst ? x.stock > 0 || x.qty > 0 : x.qty > 0))
      .sort((a, b) => (worst ? a.revenue - b.revenue : b.revenue - a.revenue))
      .slice(0, 8);
    return reply(
      worst ? (ar ? `أقل الأصناف مبيعًا في ${label}:` : `Slowest products ${label}:`) : ar ? `الأكثر مبيعًا في ${label}:` : `Top products ${label}:`,
      [],
      [{ kind: "table", columns: ["name", "qty", "revenue"], rows: list.map((x) => [x.name, num(x.qty, 2), money(x.revenue)]) }],
    );
  }

  if (s.together >= 0.85) {
    if (!data.pairs.length) return reply(ar ? "مفيش أصناف بتتشال مع بعض بشكل واضح لسه." : "No clear pairs yet.");
    return reply(
      ar ? "الأصناف اللي الزباين بتشتريها مع بعض:" : "Products customers buy together:",
      [],
      [{ kind: "table", columns: ["a", "b", "baskets"], rows: data.pairs.slice(0, 8).map((x) => [x.aName, x.bName, num(x.together)]) }],
    );
  }

  if (s.hours >= 0.85 && s.hours >= s.sales) {
    const byHour = new Map<number, number>();
    const byDay = new Map<number, number>();
    for (const c of data.hourly) {
      byHour.set(c.hour, (byHour.get(c.hour) ?? 0) + c.revenue);
      byDay.set(c.weekday, (byDay.get(c.weekday) ?? 0) + c.revenue);
    }
    const hours = [...byHour].sort((a, b) => b[1] - a[1]);
    const days = [...byDay].sort((a, b) => b[1] - a[1]);
    if (!hours.length) return reply(ar ? "مفيش مبيعات كفاية." : "Not enough sales yet.");
    const h = (x: number) => `${x % 12 || 12}${ar ? (x < 12 ? " ص" : " م") : x < 12 ? "am" : "pm"}`;
    return reply(
      ar
        ? `أزحم ساعات: ${hours.slice(0, 3).map(([x]) => h(x)).join("، ")}. أهدى ساعات: ${hours.slice(-3).map(([x]) => h(x)).join("، ")}.\nأقوى يوم ${weekdayName(days[0][0], lang)} وأضعف يوم ${weekdayName(days[days.length - 1][0], lang)}.`
        : `Busiest hours: ${hours.slice(0, 3).map(([x]) => h(x)).join(", ")}. Quietest: ${hours.slice(-3).map(([x]) => h(x)).join(", ")}.\nBest day ${weekdayName(days[0][0], lang)}, weakest ${weekdayName(days[days.length - 1][0], lang)}.`,
    );
  }

  if (s.categories >= 0.85) {
    return reply(
      ar ? `المبيعات حسب القسم في ${label}:` : `Sales by category ${label}:`,
      [],
      [{ kind: "table", columns: ["category", "revenue", "change"], rows: data.categories.map((c) => [c.category, money(c.revenue), c.prevRevenue ? `${change(c.revenue, c.prevRevenue)}%` : "—"]) }],
    );
  }

  if (s.money >= 0.85 && s.money >= s.sales - 0.05) {
    const margin = k.revenue ? Math.round((k.grossProfit / k.revenue) * 100) : 0;
    return reply(
      ar
        ? `في ${label}: دخل ${money(k.moneyIn)} من المبيعات، وخرج ${money(k.moneyOut)} (مشتريات ${money(k.purchases)} ومصروفات ${money(k.expenses)}). الصافي ${money(k.net)}، ومجمل الربح ${money(k.grossProfit)} بهامش ${num(margin)}%.`
        : `${cap(label)}: ${money(k.moneyIn)} came in from sales and ${money(k.moneyOut)} went out (purchases ${money(k.purchases)}, expenses ${money(k.expenses)}). Net ${money(k.net)}; gross profit ${money(k.grossProfit)} at a ${num(margin)}% margin.`,
      [],
      [{ kind: "metrics", metrics: [
        { label: ar ? "دخل" : "In", value: money(k.moneyIn) },
        { label: ar ? "خرج" : "Out", value: money(k.moneyOut) },
        { label: ar ? "الصافي" : "Net", value: money(k.net) },
      ] }],
    );
  }

  if (s.sales >= 0.8 || p.range) {
    const c = change(k.revenue, pk.revenue);
    const trend =
      c === null ? "" : ar ? ` (${c >= 0 ? "زيادة" : "نقص"} ${num(Math.abs(c))}% عن الفترة اللي قبلها)` : ` (${c >= 0 ? "up" : "down"} ${num(Math.abs(c))}% on the period before)`;
    const best = data.products[0];
    return reply(
      ar
        ? `مبيعات ${label}: ${money(k.revenue)}${trend}، في ${num(k.orders)} فاتورة بمتوسط ${money(k.avgTicket)}.${best?.qty ? `\nأكتر صنف: ${best.name} بـ ${money(best.revenue)}.` : ""}`
        : `Sales ${label}: ${money(k.revenue)}${trend}, from ${num(k.orders)} receipts averaging ${money(k.avgTicket)}.${best?.qty ? `\nTop product: ${best.name} at ${money(best.revenue)}.` : ""}`,
      [],
      [{ kind: "metrics", metrics: [
        { label: ar ? "المبيعات" : "Sales", value: money(k.revenue), delta: c ?? undefined },
        { label: ar ? "الفواتير" : "Receipts", value: num(k.orders), delta: change(k.orders, pk.orders) ?? undefined },
        { label: ar ? "الربح" : "Profit", value: money(k.grossProfit), delta: change(k.grossProfit, pk.grossProfit) ?? undefined },
      ] }],
    );
  }

  if (p.page) {
    const names = ar ? PAGE_NAMES_AR : PAGE_NAMES_EN;
    return reply(ar ? `فتحتلك ${names[p.page]}.` : `Opened ${names[p.page]}.`, [{ type: "navigate", page: p.page }]);
  }

  return reply(
    ar
      ? "مش متأكد قصدك إيه. جرّب مثلًا: «مبيعات النهارده»، «سعر البيبسي»، «إيه اللي هيخلص»، أو «افتح المشتريات»."
      : 'Not sure what you meant. Try "sales today", "price of pepsi", "what is running out" or "open purchases".',
  );
}

const PAGE_NAMES_AR: Record<PageId, string> = {
  dashboard: "الرئيسية",
  pos: "الكاشير",
  products: "الأصناف",
  inventory: "المخزون",
  purchases: "المشتريات",
  money: "الداخل والخارج",
  insights: "التحليلات",
  import: "الرفع من Excel",
  settings: "الإعدادات",
};
const PAGE_NAMES_EN: Record<PageId, string> = {
  dashboard: "the dashboard",
  pos: "the point of sale",
  products: "products",
  inventory: "inventory",
  purchases: "purchases",
  money: "money in & out",
  insights: "insights",
  import: "Excel import",
  settings: "settings",
};

function cap(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function rangeLabel(range: DateRange, lang: Lang): string {
  const today = day(new Date());
  const ar = lang === "ar";
  if (range.from === today && range.to === today) return ar ? "النهارده" : "today";
  if (range.from === addDays(today, -1) && range.to === range.from) return ar ? "امبارح" : "yesterday";
  const f = (d: string) => new Date(`${d}T12:00:00`).toLocaleDateString(ar ? "ar-EG" : "en-GB", { day: "numeric", month: "short" });
  return ar ? `الفترة من ${f(range.from)} لـ ${f(range.to)}` : `from ${f(range.from)} to ${f(range.to)}`;
}

const cache = new Map<string, { at: number; data: Promise<AnalyticsDataset> }>();
function dataset(backend: Backend, range: DateRange): Promise<AnalyticsDataset> {
  const key = `${range.from}|${range.to}`;
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < 30_000) return hit.data;
  const data = backend.analytics.dataset(range);
  cache.set(key, { at: Date.now(), data });
  data.catch(() => cache.delete(key));
  return data;
}

export function clearAgentCache(): void {
  cache.clear();
}

