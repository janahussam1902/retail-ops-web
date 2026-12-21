import type { ReactNode } from "react";
import {
  Boxes,
  FileSpreadsheet,
  LayoutDashboard,
  Moon,
  Package,
  Settings,
  ShoppingCart,
  Sparkles,
  Sun,
  Truck,
  Wallet,
} from "lucide-react";
import type { PageId } from "../../shared/types";
import { useApp } from "../app/store";
import { AgentBar, AgentDrawer, useAssistant } from "./AgentPanel";
import { Toasts } from "./ui";
import { RuntimeControls } from "../api/runtime";

const NAV: { id: PageId; icon: typeof LayoutDashboard; group: "sell" | "stock" | "analyse" | "system" }[] = [
  { id: "dashboard", icon: LayoutDashboard, group: "analyse" },
  { id: "insights", icon: Sparkles, group: "analyse" },
  { id: "money", icon: Wallet, group: "analyse" },
  { id: "pos", icon: ShoppingCart, group: "sell" },
  { id: "products", icon: Package, group: "stock" },
  { id: "inventory", icon: Boxes, group: "stock" },
  { id: "purchases", icon: Truck, group: "stock" },
  { id: "import", icon: FileSpreadsheet, group: "system" },
  { id: "settings", icon: Settings, group: "system" },
];

const GROUPS = {
  ar: { analyse: "التحليل", sell: "البيع", stock: "البضاعة", system: "النظام" },
  en: { analyse: "Analyse", sell: "Sell", stock: "Stock", system: "System" },
};

export function Shell({ children, toolbar }: { children: ReactNode; toolbar?: ReactNode }) {
  const app = useApp();
  const { t, lang, page, navigate, settings, online, themeMode, setThemeMode, agentOpen } = app;
  const assistant = useAssistant();
  const dark = document.documentElement.dataset.theme === "dark";
  let lastGroup = "";

  return (
    <div className="shell">
      <nav className="rail" aria-label="main">
        <div className="brand">
          <div className="brand-mark" aria-hidden>
            {lang === "ar" ? "ر" : "R"}
          </div>
          <div className="brand-text">
            <div className="brand-name">{settings?.storeName || t.appName}</div>
            <div className="brand-sub">{t.appName}</div>
          </div>
        </div>
        {NAV.map((item) => {
          const header = item.group !== lastGroup ? GROUPS[lang][item.group] : null;
          lastGroup = item.group;
          const Icon = item.icon;
          return (
            <div key={item.id}>
              {header && <div className="nav-group">{header}</div>}
              <button
                className={`nav-item${item.id === "insights" ? " ai" : ""}`}
                aria-current={page === item.id ? "page" : undefined}
                onClick={() => navigate(item.id)}
                title={t.nav[item.id]}
              >
                <Icon size={18} strokeWidth={1.8} />
                <span>{t.nav[item.id]}</span>
              </button>
            </div>
          );
        })}
        <div className="rail-foot">
          <span className={`dot${online ? "" : " off"}`} />
          <span>{online ? t.common.online : t.common.offline}</span>
        </div>
      </nav>

      <header className="topbar">
        <h1 className="page-title">{t.nav[page]}</h1>
        {toolbar}
        <div className="topbar-spacer" />
        <RuntimeControls />
        <AgentBar assistant={assistant} />
        <button
          className="icon-btn"
          onClick={() => setThemeMode(dark ? "light" : "dark")}
          aria-label={dark ? t.settings.light : t.settings.dark}
          title={themeMode === "system" ? t.settings.system : undefined}
        >
          {dark ? <Sun size={16} /> : <Moon size={16} />}
        </button>
        <button className="icon-btn" onClick={() => app.setLang(lang === "ar" ? "en" : "ar")} aria-label="language" style={{ width: "auto", padding: "0 10px", fontWeight: 600 }}>
          {lang === "ar" ? "EN" : "ع"}
        </button>
      </header>

      <main className="content">{children}</main>
      {agentOpen && <AgentDrawer assistant={assistant} />}
      <Toasts />
    </div>
  );
}

export function RangePicker() {
  const { t, preset, setPreset, range } = useApp();
  const presets = ["today", "7d", "30d", "month", "lastMonth", "90d"] as const;
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      <select
        className="input"
        style={{ width: "auto", height: 34 }}
        value={preset}
        onChange={(e) => setPreset(e.target.value as typeof preset, e.target.value === "custom" ? range : undefined)}
        aria-label={t.range.vsPrevious}
      >
        {presets.map((p) => (
          <option key={p} value={p}>
            {t.range[p]}
          </option>
        ))}
        <option value="custom">{t.range.custom}</option>
      </select>
      {preset === "custom" && (
        <>
          <input className="input" type="date" style={{ height: 34, width: 150 }} value={range.from} max={range.to} onChange={(e) => e.target.value && setPreset("custom", { ...range, from: e.target.value })} aria-label={t.range.from} />
          <input className="input" type="date" style={{ height: 34, width: 150 }} value={range.to} min={range.from} onChange={(e) => e.target.value && setPreset("custom", { ...range, to: e.target.value })} aria-label={t.range.to} />
        </>
      )}
    </div>
  );
}

