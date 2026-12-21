import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { AgentAction, AppSettings, DateRange, Lang, PageId, Product, ThemeMode } from "../../shared/types";
import { STRINGS, type Strings } from "../i18n/strings";
import { presetRange, type RangePreset } from "./dates";
import { backend, BackendError } from "../api/backend";
import { formatMoney, fmtNum } from "../../shared/insights";

export interface CartItem {
  product: Product;
  qty: number;
}

interface Toast {
  id: number;
  text: string;
  kind: "info" | "error";
}

interface AppState {
  lang: Lang;
  t: Strings;
  dir: "rtl" | "ltr";
  setLang(lang: Lang): void;
  themeMode: ThemeMode;
  setThemeMode(mode: ThemeMode): void;
  page: PageId;
  params: Record<string, string>;
  navigate(page: PageId, params?: Record<string, string>): void;
  preset: RangePreset;
  range: DateRange;
  setPreset(preset: RangePreset, custom?: DateRange): void;
  settings: AppSettings | null;
  reloadSettings(): Promise<void>;
  online: boolean;
  toasts: Toast[];
  toast(text: string, kind?: Toast["kind"]): void;
  fail(error: unknown): void;
  cart: CartItem[];
  addToCart(product: Product, qty?: number): void;
  setCartQty(productId: number, qty: number): void;
  clearCart(): void;
  agentOpen: boolean;
  setAgentOpen(open: boolean): void;
  dataVersion: number;
  bumpData(): void;
  runActions(actions: AgentAction[]): Promise<void>;
  money(minor: number, compact?: boolean): string;
  num(value: number, digits?: number): string;
}

const Ctx = createContext<AppState | null>(null);

const stored = <T,>(key: string, fallback: T): T => {
  try {
    const value = localStorage.getItem(key);
    return value ? (JSON.parse(value) as T) : fallback;
  } catch {
    return fallback;
  }
};
const remember = (key: string, value: unknown) => {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* storage can be unavailable; the choice then lasts for this session */
  }
};

export function AppProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => stored("lang", "ar"));
  const [themeMode, setThemeState] = useState<ThemeMode>(() => stored("theme", "system"));
  const [systemDark, setSystemDark] = useState(() => window.matchMedia("(prefers-color-scheme: dark)").matches);
  const [page, setPage] = useState<PageId>("dashboard");
  const [params, setParams] = useState<Record<string, string>>({});
  const [preset, setPresetState] = useState<RangePreset>(() => stored("preset", "30d"));
  const [custom, setCustom] = useState<DateRange>(() => stored("customRange", presetRange("30d")));
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [online, setOnline] = useState(navigator.onLine);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [cart, setCart] = useState<CartItem[]>(() => stored("cart", []));
  const [agentOpen, setAgentOpen] = useState(false);
  const [dataVersion, setDataVersion] = useState(0);

  const t = STRINGS[lang];
  const dir = lang === "ar" ? "rtl" : "ltr";
  const resolvedTheme = themeMode === "system" ? (systemDark ? "dark" : "light") : themeMode;

  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = dir;
    document.documentElement.dataset.theme = resolvedTheme;
  }, [lang, dir, resolvedTheme]);

  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => setSystemDark(media.matches);
    media.addEventListener("change", onChange);
    const up = () => setOnline(true);
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      media.removeEventListener("change", onChange);
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }, []);

  useEffect(() => {
    remember("cart", cart);
  }, [cart]);

  const reloadSettings = useCallback(async () => {
    setSettings(await backend.settings.get());
  }, []);
  useEffect(() => {
    reloadSettings().catch(() => undefined);
  }, [reloadSettings]);

  const toast = useCallback((text: string, kind: Toast["kind"] = "info") => {
    const id = Date.now() + Math.random();
    setToasts((list) => [...list, { id, text, kind }]);
    setTimeout(() => setToasts((list) => list.filter((x) => x.id !== id)), kind === "error" ? 5000 : 2800);
  }, []);

  const fail = useCallback(
    (error: unknown) => {
      const code = error instanceof BackendError ? error.code : "internal";
      const detail = error instanceof Error ? error.message : "";
      const base = t.errors[code] ?? t.errors.internal;
      toast(code === "invalid" || code === "internal" || code === "import_failed" ? `${base}: ${detail}` : base, "error");
    },
    [t, toast],
  );

  const range = preset === "custom" ? custom : presetRange(preset);

  const value = useMemo<AppState>(() => {
    const addToCart = (product: Product, qty = 1) =>
      setCart((lines) => {
        const existing = lines.find((l) => l.product.id === product.id);
        if (existing) return lines.map((l) => (l.product.id === product.id ? { ...l, qty: l.qty + qty } : l));
        return [...lines, { product, qty }];
      });
    const state: AppState = {
      lang,
      t,
      dir,
      setLang: (next) => {
        setLangState(next);
        remember("lang", next);
      },
      themeMode,
      setThemeMode: (mode) => {
        setThemeState(mode);
        remember("theme", mode);
      },
      page,
      params,
      navigate: (next, nextParams = {}) => {
        setPage(next);
        setParams(nextParams);
      },
      preset,
      range,
      setPreset: (next, customRange) => {
        setPresetState(next);
        remember("preset", next);
        if (customRange) {
          setCustom(customRange);
          remember("customRange", customRange);
        }
      },
      settings,
      reloadSettings,
      online,
      toasts,
      toast,
      fail,
      cart,
      addToCart,
      setCartQty: (productId, qty) =>
        setCart((lines) =>
          qty <= 0 ? lines.filter((l) => l.product.id !== productId) : lines.map((l) => (l.product.id === productId ? { ...l, qty } : l)),
        ),
      clearCart: () => setCart([]),
      agentOpen,
      setAgentOpen,
      dataVersion,
      bumpData: () => setDataVersion((v) => v + 1),
      runActions: async (actions) => {
        for (const action of actions) {
          if (action.type === "navigate") {
            setPage(action.page);
            setParams(action.params ?? {});
          } else if (action.type === "set_theme") state.setThemeMode(action.mode);
          else if (action.type === "set_language") state.setLang(action.lang);
          else if (action.type === "set_range") state.setPreset("custom", action.range);
          else if (action.type === "add_to_cart") {
            const [product] = (await backend.products.list()).filter((p) => p.id === action.productId);
            if (product) addToCart(product, action.qty);
          }
        }
      },
      money: (minor, compact) => formatMoney(minor, lang, compact),
      num: (n, digits = 0) => fmtNum(n, lang, digits),
    };
    return state;
  }, [lang, t, dir, themeMode, page, params, preset, range.from, range.to, settings, reloadSettings, online, toasts, toast, fail, cart, agentOpen, dataVersion]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useApp(): AppState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useApp outside AppProvider");
  return ctx;
}

/** Loads data for the current screen and reloads when its inputs or the data change. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]): { data: T | null; loading: boolean; error: unknown; reload(): void } {
  const { dataVersion } = useApp();
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setLoading(true);
    load()
      .then((value) => {
        if (live) {
          setData(value);
          setError(null);
        }
      })
      .catch((e) => live && setError(e))
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, dataVersion, tick]);
  return { data, loading, error, reload: () => setTick((x) => x + 1) };
}
