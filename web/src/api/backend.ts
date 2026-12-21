import type {
  AgentReply,
  AiStatus,
  AnalyticsDataset,
  AppSettings,
  Backend,
  ChatTurn,
  DateRange,
  Expense,
  ImportKind,
  ImportPreview,
  ImportResult,
  Lang,
  Product,
  ProductInput,
  Purchase,
  PurchaseInput,
  Recommendation,
  Sale,
  SaleInput,
  Shift,
  StockMove,
} from "../../shared/types";
import { session, workingLocation } from "./session";

export class BackendError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

// the API's error codes mapped to the ones the screens translate
const CODES: Record<string, string> = {
  invalid_request: "invalid",
  conflict: "duplicate",
  insufficient_stock: "out_of_stock",
  forbidden: "invalid",
};

async function request<T>(method: string, path: string, body?: unknown, form?: FormData): Promise<T> {
  const headers: Record<string, string> = {};
  const token = session.get().token;
  if (token) headers.authorization = `Bearer ${token}`;
  if (body !== undefined) headers["content-type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(path, { method, headers, body: form ?? (body !== undefined ? JSON.stringify(body) : undefined) });
  } catch {
    throw new BackendError("internal", "the server cannot be reached");
  }
  if (response.status === 401) {
    session.signOut();
    throw new BackendError("invalid", "signed out, sign in again");
  }
  if (response.status === 204) return undefined as T;
  const type = response.headers.get("content-type") ?? "";
  const payload = type.includes("json") ? await response.json() : await response.arrayBuffer();
  if (!response.ok) {
    const p = payload as { error?: string; message?: string; detail?: { msg: string }[] | string };
    const detail = Array.isArray(p.detail) ? p.detail.map((d) => d.msg).join("; ") : (p.detail ?? "");
    throw new BackendError(CODES[p.error ?? ""] ?? p.error ?? "internal", p.message ?? detail ?? response.statusText);
  }
  return payload as T;
}

const qs = (params: Record<string, string | number | null | undefined>) =>
  new URLSearchParams(Object.entries(params).filter(([, v]) => v !== null && v !== undefined).map(([k, v]) => [k, String(v)])).toString();

// ---- shapes of the API ----

interface ApiProduct {
  id: number;
  sku: string;
  name: string;
  unit: string;
  price_minor: number;
  barcode: string | null;
  is_active: boolean;
  cost_minor: number;
  category: string;
}
interface ApiStock {
  location_id: number;
  product_id: number;
  quantity: number;
}
interface ApiSale {
  id: number;
  reference: string;
  created_at: string;
  total_minor: number;
  change_minor: number;
  voided_at: string | null;
  lines: { product_id: number; quantity: number; unit_price_minor: number; line_total_minor: number }[];
  payments: { method: string; amount_minor: number }[];
}
interface ApiShift {
  id: number;
  opened_at: string;
  opening_float_minor: number;
}
interface ApiOrder {
  id: number;
  reference: string;
  supplier_code: string;
  location_id: number;
  created_at: string;
  lines: { id: number; product_id: number; quantity_ordered: number; quantity_received: number; unit_cost_minor: number }[];
}

let productCache: { at: number; list: ApiProduct[] } | null = null;

async function apiProducts(fresh = false): Promise<ApiProduct[]> {
  if (!fresh && productCache && Date.now() - productCache.at < 15_000) return productCache.list;
  const list: ApiProduct[] = [];
  for (let offset = 0; ; offset += 1000) {
    const page = await request<ApiProduct[]>("GET", `/api/v1/products?${qs({ limit: 1000, offset })}`);
    list.push(...page);
    if (page.length < 1000) break;
  }
  productCache = { at: Date.now(), list };
  return list;
}

async function stockByProduct(): Promise<Map<number, number>> {
  const location = session.get().locationId;
  const totals = new Map<number, number>();
  for (let offset = 0; ; offset += 1000) {
    const page = await request<ApiStock[]>("GET", `/api/v1/stock?${qs({ location_id: location, limit: 1000, offset })}`);
    for (const row of page) totals.set(row.product_id, (totals.get(row.product_id) ?? 0) + row.quantity);
    if (page.length < 1000) break;
  }
  return totals;
}

function toProduct(p: ApiProduct, stock: Map<number, number>): Product {
  return {
    id: p.id,
    sku: p.sku,
    barcode: p.barcode,
    name: p.name,
    category: p.category,
    unit: p.unit,
    price: p.price_minor,
    cost: p.cost_minor,
    minStock: 0,
    stock: stock.get(p.id) ?? 0,
    isActive: p.is_active,
  };
}

async function products(query = "", includeInactive = false): Promise<Product[]> {
  const [list, stock] = await Promise.all([apiProducts(), stockByProduct()]);
  const out = list.filter((p) => includeInactive || p.is_active).map((p) => toProduct(p, stock));
  if (!query.trim()) return out.sort((a, b) => a.name.localeCompare(b.name));
  const { rankProducts } = await import("../../shared/search");
  return rankProducts(out, query);
}

function toSale(s: ApiSale, names: Map<number, string>): Sale {
  const card = s.payments.filter((p) => p.method === "card").reduce((sum, p) => sum + p.amount_minor, 0);
  const cash = s.payments.filter((p) => p.method === "cash").reduce((sum, p) => sum + p.amount_minor, 0);
  return {
    id: s.id,
    ref: s.reference,
    createdAt: s.created_at,
    subtotal: s.total_minor,
    discount: 0,
    total: s.total_minor,
    paidCash: cash,
    paidCard: card,
    changeDue: s.change_minor,
    status: s.voided_at ? "void" : "completed",
    lines: s.lines.map((l) => ({ productId: l.product_id, name: names.get(l.product_id) ?? `#${l.product_id}`, qty: l.quantity, unitPrice: l.unit_price_minor, total: l.line_total_minor })),
  };
}

async function currentShift(): Promise<ApiShift | null> {
  return request<ApiShift | null>("GET", `/api/v1/pos/shifts/current?${qs({ location_id: workingLocation() })}`);
}

const imports = new Map<string, { kind: ImportKind; file: Blob; name: string }>();

function fileForm(file: Blob, name: string, fields: Record<string, string> = {}): FormData {
  const form = new FormData();
  form.append("file", file, name);
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  return form;
}

function localSettings(): Pick<AppSettings, "storeName" | "speakReplies"> {
  try {
    return { storeName: "", speakReplies: false, ...JSON.parse(localStorage.getItem("settings") ?? "{}") };
  } catch {
    return { storeName: "", speakReplies: false };
  }
}

export const backend: Backend = {
  runtime: "web",
  importKinds: ["products", "stock", "sales", "expenses"],
  shifts: {
    async current(): Promise<Shift | null> {
      const s = await currentShift();
      return s ? { id: s.id, openedAt: s.opened_at, openingFloat: s.opening_float_minor } : null;
    },
    async open(openingFloat) {
      const s = await request<ApiShift>("POST", "/api/v1/pos/shifts", { location_id: workingLocation(), opening_float_minor: openingFloat });
      return { id: s.id, openedAt: s.opened_at, openingFloat: s.opening_float_minor };
    },
    async close(countedCash) {
      const shift = await currentShift();
      if (!shift) throw new BackendError("invalid", "no shift is open");
      const result = await request<{ shift: { expected_cash_minor: number; variance_minor: number } }>(
        "POST",
        `/api/v1/pos/shifts/${shift.id}/close`,
        { closing_count_minor: countedCash },
      );
      return { expected: result.shift.expected_cash_minor, variance: result.shift.variance_minor };
    },
  },
  products: {
    list: (query, opts) => products(query, opts?.includeInactive),
    async byBarcode(code) {
      try {
        const p = await request<ApiProduct>("GET", `/api/v1/products/by-barcode/${encodeURIComponent(code.trim())}`);
        return toProduct(p, await stockByProduct());
      } catch {
        const all = await products();
        return all.find((p) => p.sku === code.trim().toUpperCase()) ?? null;
      }
    },
    async save(input: ProductInput & { id?: number }) {
      const body = {
        sku: input.sku,
        name: input.name,
        unit: input.unit || "unit",
        price_minor: Math.round(input.price),
        barcode: input.barcode || null,
        cost_minor: Math.round(input.cost),
        category: input.category,
      };
      const saved = input.id
        ? await request<ApiProduct>("PATCH", `/api/v1/products/${input.id}`, body)
        : await request<ApiProduct>("POST", "/api/v1/products", body);
      productCache = null;
      if (!input.id && input.stock) await backend.products.adjustStock(saved.id, input.stock, "opening stock");
      return toProduct(saved, await stockByProduct());
    },
    async setActive(id, active) {
      await request("PATCH", `/api/v1/products/${id}`, { is_active: active });
      productCache = null;
    },
    async adjustStock(id, delta, note) {
      await request("POST", "/api/v1/stock/adjustments", {
        location_id: workingLocation(),
        product_id: id,
        quantity_delta: Math.round(delta),
        client_reference: `adj-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`,
        note: note.length >= 3 ? note : `${note} (manual)`,
      });
    },
    async categories() {
      return [...new Set((await apiProducts()).map((p) => p.category).filter(Boolean))].sort();
    },
  },
  sales: {
    async create(input: SaleInput) {
      const shift = await currentShift();
      if (!shift) throw new BackendError("invalid", "open a shift first");
      if (input.discount) throw new BackendError("invalid", "discounts are not supported by this server yet");
      if (input.lines.some((l) => !Number.isInteger(l.qty))) throw new BackendError("invalid", "quantities must be whole numbers");
      const payments = [
        ...(input.paidCard > 0 ? [{ method: "card", amount_minor: input.paidCard }] : []),
        ...(input.paidCash > 0 ? [{ method: "cash", amount_minor: input.paidCash }] : []),
      ];
      const sale = await request<ApiSale>("POST", "/api/v1/pos/sales", {
        shift_id: shift.id,
        client_reference: input.clientReference,
        lines: input.lines.map((l) => ({ product_id: l.productId, quantity: l.qty })),
        payments,
      });
      productCache = null;
      return toSale(sale, new Map((await apiProducts()).map((p) => [p.id, p.name])));
    },
    async list(range: DateRange, limit = 100) {
      const since = new Date(`${range.from}T00:00:00`).toISOString();
      const rows = await request<ApiSale[]>("GET", `/api/v1/pos/sales?${qs({ location_id: session.get().locationId, since, limit: Math.min(limit, 200) })}`);
      const end = new Date(`${range.to}T23:59:59.999`).getTime();
      const names = new Map((await apiProducts()).map((p) => [p.id, p.name]));
      return rows.filter((s) => Date.parse(s.created_at) <= end).map((s) => toSale(s, names));
    },
    async void(id, reason) {
      await request("POST", `/api/v1/pos/sales/${id}/void`, { reason: reason.length >= 3 ? reason : `${reason} (void)` });
    },
  },
  purchases: {
    async create(input: PurchaseInput) {
      const name = input.supplier.trim() || "General";
      const suppliers = await request<{ id: number; code: string; name: string }[]>("GET", "/api/v1/purchasing/suppliers");
      let supplier = suppliers.find((s) => s.name.trim().toLowerCase() === name.toLowerCase());
      if (!supplier) {
        const code = `S${Date.now().toString(36).toUpperCase()}`;
        supplier = await request("POST", "/api/v1/purchasing/suppliers", { code, name });
      }
      const order = await request<ApiOrder>("POST", "/api/v1/purchasing/orders", {
        supplier_id: supplier!.id,
        location_id: workingLocation(),
        lines: input.lines.map((l) => ({ product_id: l.productId, quantity: Math.round(l.qty), unit_cost_minor: Math.round(l.unitCost) })),
      });
      await request("POST", `/api/v1/purchasing/orders/${order.id}/receipts`, {
        client_reference: input.clientReference,
        lines: order.lines.map((l) => ({ order_line_id: l.id, quantity: l.quantity_ordered })),
      });
      productCache = null;
      return { id: order.id, ref: order.reference, supplier: name, createdAt: order.created_at, total: order.lines.reduce((s, l) => s + l.quantity_ordered * l.unit_cost_minor, 0), lineCount: order.lines.length };
    },
    async list(range: DateRange): Promise<Purchase[]> {
      const [orders, suppliers] = await Promise.all([
        request<ApiOrder[]>("GET", "/api/v1/purchasing/orders?limit=500"),
        request<{ code: string; name: string }[]>("GET", "/api/v1/purchasing/suppliers"),
      ]);
      const names = new Map(suppliers.map((s) => [s.code, s.name]));
      const from = new Date(`${range.from}T00:00:00`).getTime();
      const to = new Date(`${range.to}T23:59:59.999`).getTime();
      const location = session.get().locationId;
      return orders
        .filter((o) => Date.parse(o.created_at) >= from && Date.parse(o.created_at) <= to && (location === null || o.location_id === location))
        .map((o) => ({
          id: o.id,
          ref: o.reference,
          supplier: names.get(o.supplier_code) ?? o.supplier_code,
          createdAt: o.created_at,
          total: o.lines.reduce((s, l) => s + (l.quantity_received || l.quantity_ordered) * l.unit_cost_minor, 0),
          lineCount: o.lines.length,
        }));
    },
  },
  expenses: {
    async create(input) {
      const e = await request<{ id: number; spent_at: string; category: string; amount_minor: number; note: string | null }>("POST", "/api/v1/expenses", {
        location_id: workingLocation(),
        category: input.category,
        amount_minor: input.amount,
        note: input.note || null,
      });
      return { id: e.id, createdAt: e.spent_at, category: e.category, amount: e.amount_minor, note: e.note };
    },
    async list(range): Promise<Expense[]> {
      const rows = await request<{ id: number; spent_at: string; category: string; amount_minor: number; note: string | null }[]>(
        "GET",
        `/api/v1/expenses?${qs({ from: range.from, to: range.to, location_id: session.get().locationId })}`,
      );
      return rows.map((e) => ({ id: e.id, createdAt: e.spent_at, category: e.category, amount: e.amount_minor, note: e.note }));
    },
    remove: (id) => request("DELETE", `/api/v1/expenses/${id}`),
  },
  inventory: {
    async moves(limit = 60, productId?: number): Promise<StockMove[]> {
      const rows = await request<{ id: number; product_id: number; quantity_delta: number; reason: string; reference: string | null; note: string | null; created_at: string }[]>(
        "GET",
        `/api/v1/stock/movements?${qs({ location_id: session.get().locationId, product_id: productId, limit })}`,
      );
      const names = new Map((await apiProducts()).map((p) => [p.id, p.name]));
      const reasons: Record<string, string> = { receipt: "purchase", sale_void: "void", issue: "adjustment", transfer_in: "purchase", transfer_out: "sale" };
      return rows.map((m) => ({
        id: m.id,
        productId: m.product_id,
        productName: names.get(m.product_id) ?? `#${m.product_id}`,
        delta: m.quantity_delta,
        reason: reasons[m.reason] ?? m.reason,
        ref: m.reference,
        note: m.note,
        createdAt: m.created_at,
      }));
    },
  },
  analytics: {
    dataset: (range) => request<AnalyticsDataset>("GET", `/api/v1/analytics/dataset?${qs({ from: range.from, to: range.to, location_id: session.get().locationId })}`),
  },
  imports: {
    async preview(kind, file, fileName): Promise<ImportPreview> {
      const blob = new Blob([file]);
      const preview = await request<ImportPreview>("POST", `/api/v1/imports/${kind}/preview`, undefined, fileForm(blob, fileName));
      const token = `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
      imports.set(token, { kind, file: blob, name: fileName });
      return { ...preview, token };
    },
    async commit(token, mapping): Promise<ImportResult> {
      const pending = imports.get(token);
      if (!pending) throw new BackendError("import_failed", "choose the file again");
      imports.delete(token);
      productCache = null;
      return request<ImportResult>(
        "POST",
        `/api/v1/imports/${pending.kind}/commit`,
        undefined,
        fileForm(pending.file, pending.name, { mapping: JSON.stringify(mapping), location_id: String(workingLocation()) }),
      );
    },
    async template(kind) {
      const data = await request<ArrayBuffer>("GET", `/api/v1/imports/${kind}/template`);
      return { fileName: `${kind}-template.xlsx`, data };
    },
  },
  ai: {
    status: () => request<AiStatus>("GET", "/api/v1/ai/status"),
    chat: (history: ChatTurn[], message: string, lang: Lang) =>
      request<AgentReply>("POST", "/api/v1/ai/chat", { history: history.slice(-20), message, lang, location_id: session.get().locationId }),
    recommend: (dataset: AnalyticsDataset, local: Recommendation[], lang: Lang) =>
      request<Recommendation[]>("POST", "/api/v1/ai/recommend", { from: dataset.range.from, to: dataset.range.to, lang, local, location_id: session.get().locationId }),
    async transcribe(audio, mime, lang) {
      const form = fileForm(new Blob([audio], { type: mime }), "speech.webm", { lang });
      return (await request<{ text: string }>("POST", "/api/v1/ai/transcribe", undefined, form)).text;
    },
  },
  settings: {
    async get(): Promise<AppSettings> {
      const status = await request<AiStatus>("GET", "/api/v1/ai/status").catch(() => ({ configured: false, model: "" }));
      return { ...localSettings(), currency: "EGP", aiModel: status.model, aiConfigured: status.configured };
    },
    async save(patch) {
      const next = { ...localSettings(), ...(patch.storeName !== undefined ? { storeName: patch.storeName } : {}), ...(patch.speakReplies !== undefined ? { speakReplies: patch.speakReplies } : {}) };
      try {
        localStorage.setItem("settings", JSON.stringify(next));
      } catch {
        /* kept for this visit only */
      }
      return backend.settings.get();
    },
  },
};
