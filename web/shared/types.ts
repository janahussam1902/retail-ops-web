/** Contract between the screens and whatever stores the data (SQLite here, the REST API on the web). */

export type Lang = "ar" | "en";
export type ThemeMode = "light" | "dark" | "system";

/** Money is always in piastres. */
export type Minor = number;

export interface Product {
  id: number;
  sku: string;
  barcode: string | null;
  name: string;
  category: string;
  unit: string;
  price: Minor;
  cost: Minor;
  minStock: number;
  stock: number;
  isActive: boolean;
}

export type ProductInput = Omit<Product, "id" | "stock" | "isActive"> & {
  stock?: number;
  isActive?: boolean;
};

export interface CartLine {
  productId: number;
  qty: number;
  /** price override in piastres, defaults to the product price */
  unitPrice?: Minor;
}

export interface SaleInput {
  lines: CartLine[];
  discount: Minor;
  paidCash: Minor;
  paidCard: Minor;
  clientReference: string;
}

export interface SaleLine {
  productId: number;
  name: string;
  qty: number;
  unitPrice: Minor;
  total: Minor;
}

export interface Sale {
  id: number;
  ref: string;
  createdAt: string;
  subtotal: Minor;
  discount: Minor;
  total: Minor;
  paidCash: Minor;
  paidCard: Minor;
  changeDue: Minor;
  status: "completed" | "void";
  lines: SaleLine[];
}

export interface PurchaseInput {
  supplier: string;
  note?: string;
  lines: { productId: number; qty: number; unitCost: Minor }[];
  clientReference: string;
}

export interface Purchase {
  id: number;
  ref: string;
  supplier: string;
  createdAt: string;
  total: Minor;
  lineCount: number;
}

export interface Expense {
  id: number;
  createdAt: string;
  category: string;
  amount: Minor;
  note: string | null;
}

export interface StockMove {
  id: number;
  productId: number;
  productName: string;
  delta: number;
  reason: string;
  ref: string | null;
  note: string | null;
  createdAt: string;
}

/** Inclusive local dates, YYYY-MM-DD. */
export interface DateRange {
  from: string;
  to: string;
}

export interface Kpis {
  revenue: Minor;
  orders: number;
  items: number;
  avgTicket: Minor;
  grossProfit: Minor;
  /** sales revenue that came in */
  moneyIn: Minor;
  /** purchases plus expenses that went out */
  moneyOut: Minor;
  purchases: Minor;
  expenses: Minor;
  net: Minor;
}

export interface DailyPoint {
  day: string;
  revenue: Minor;
  orders: number;
  profit: Minor;
  purchases: Minor;
  expenses: Minor;
}

export interface HourCell {
  weekday: number; // 0 = Sunday
  hour: number;
  revenue: Minor;
  orders: number;
}

export interface ProductStat {
  id: number;
  name: string;
  category: string;
  qty: number;
  revenue: Minor;
  profit: Minor;
  prevQty: number;
  prevRevenue: Minor;
  stock: number;
  minStock: number;
  price: Minor;
  cost: Minor;
  lastSold: string | null;
  daysSold: number;
}

export interface CategoryStat {
  category: string;
  revenue: Minor;
  profit: Minor;
  prevRevenue: Minor;
}

export interface PairStat {
  a: number;
  b: number;
  aName: string;
  bName: string;
  together: number;
  lift: number;
}

export interface AnalyticsDataset {
  range: DateRange;
  previous: DateRange;
  days: number;
  kpis: Kpis;
  prevKpis: Kpis;
  daily: DailyPoint[];
  hourly: HourCell[];
  products: ProductStat[];
  categories: CategoryStat[];
  pairs: PairStat[];
  payments: { cash: Minor; card: Minor };
  expenseCategories: { category: string; amount: Minor }[];
  inventoryValue: Minor;
  generatedAt: string;
}

export type ImportKind = "products" | "stock" | "sales" | "purchases" | "expenses";

export interface ImportPreview {
  kind: ImportKind;
  sheet: string;
  headers: string[];
  /** field -> header index, -1 when not found */
  mapping: Record<string, number>;
  rows: Record<string, unknown>[];
  totalRows: number;
  errors: { row: number; message: string }[];
  token: string;
}

export interface ImportResult {
  created: number;
  updated: number;
  skipped: number;
  errors: { row: number; message: string }[];
}

/** What the assistant asks the screen to do. */
export type AgentAction =
  | { type: "navigate"; page: PageId; params?: Record<string, string> }
  | { type: "add_to_cart"; productId: number; qty: number }
  | { type: "set_theme"; mode: ThemeMode }
  | { type: "set_language"; lang: Lang }
  | { type: "set_range"; range: DateRange };

export type PageId =
  | "dashboard"
  | "pos"
  | "products"
  | "inventory"
  | "purchases"
  | "money"
  | "insights"
  | "import"
  | "settings";

export interface AgentBlock {
  kind: "table" | "metrics";
  title?: string;
  columns?: string[];
  rows?: (string | number)[][];
  metrics?: { label: string; value: string; delta?: number }[];
}

export interface AgentReply {
  text: string;
  actions: AgentAction[];
  blocks: AgentBlock[];
  source: "local" | "gemini";
}

export interface ChatTurn {
  role: "user" | "assistant";
  text: string;
}

export interface Recommendation {
  id: string;
  kind: string;
  title: string;
  why: string;
  action: string;
  impact: Minor;
  confidence: number; // 0..1
  priority: number; // higher first
  link?: { page: PageId; params?: Record<string, string> };
}

export interface AiStatus {
  configured: boolean;
  model: string;
}

export interface AppSettings {
  storeName: string;
  currency: string;
  aiModel: string;
  aiConfigured: boolean;
  speakReplies: boolean;
}

export interface Shift {
  id: number;
  openedAt: string;
  openingFloat: Minor;
}

/** The full surface the screens use. Each runtime supplies one implementation. */
export interface Backend {
  runtime: "desktop" | "web";
  /** what the Excel screen offers here */
  importKinds: ImportKind[];
  /** cash shifts, where the store works with them (the web edition); absent means sell freely */
  shifts?: {
    current(): Promise<Shift | null>;
    open(openingFloat: Minor): Promise<Shift>;
    close(countedCash: Minor): Promise<{ expected: Minor; variance: Minor }>;
  };
  products: {
    list(query?: string, opts?: { includeInactive?: boolean }): Promise<Product[]>;
    byBarcode(code: string): Promise<Product | null>;
    save(input: ProductInput & { id?: number }): Promise<Product>;
    setActive(id: number, active: boolean): Promise<void>;
    adjustStock(id: number, delta: number, note: string): Promise<void>;
    categories(): Promise<string[]>;
  };
  sales: {
    create(input: SaleInput): Promise<Sale>;
    list(range: DateRange, limit?: number): Promise<Sale[]>;
    void(id: number, reason: string): Promise<void>;
  };
  purchases: {
    create(input: PurchaseInput): Promise<Purchase>;
    list(range: DateRange): Promise<Purchase[]>;
  };
  expenses: {
    create(input: { category: string; amount: Minor; note?: string }): Promise<Expense>;
    list(range: DateRange): Promise<Expense[]>;
    remove(id: number): Promise<void>;
  };
  inventory: {
    moves(limit?: number, productId?: number): Promise<StockMove[]>;
  };
  analytics: {
    dataset(range: DateRange): Promise<AnalyticsDataset>;
  };
  imports: {
    preview(kind: ImportKind, file: ArrayBuffer, fileName: string): Promise<ImportPreview>;
    commit(token: string, mapping: Record<string, number>): Promise<ImportResult>;
    template(kind: ImportKind): Promise<{ fileName: string; data: ArrayBuffer }>;
  };
  ai: {
    status(): Promise<AiStatus>;
    chat(history: ChatTurn[], message: string, lang: Lang): Promise<AgentReply>;
    recommend(dataset: AnalyticsDataset, local: Recommendation[], lang: Lang): Promise<Recommendation[]>;
    transcribe(audio: ArrayBuffer, mime: string, lang: Lang): Promise<string>;
  };
  settings: {
    get(): Promise<AppSettings>;
    save(patch: Partial<AppSettings> & { apiKey?: string }): Promise<AppSettings>;
  };
}
