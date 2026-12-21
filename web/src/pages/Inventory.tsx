import { useEffect, useMemo, useState } from "react";
import { Search } from "lucide-react";
import { useApp, useLoad } from "../app/store";
import { backend } from "../api/backend";
import { coverDays } from "../../shared/insights";
import { rankProducts } from "../../shared/search";
import { dateTime, presetRange } from "../app/dates";
import { Empty, Panel } from "../components/ui";

export function Inventory() {
  const { t, money, num, lang, params, navigate } = useApp();
  const [filter, setFilter] = useState<"all" | "low" | "out">((params.filter as "low") ?? "all");
  const [query, setQuery] = useState(params.search ?? "");
  useEffect(() => {
    if (params.filter) setFilter(params.filter as "low");
    if (params.search) setQuery(params.search);
  }, [params.filter, params.search]);
  const month = presetRange("30d");
  const { data } = useLoad(() => backend.analytics.dataset(month), [month.from]);
  const { data: products } = useLoad(() => backend.products.list(), []);
  const { data: moves } = useLoad(() => backend.inventory.moves(60), []);

  const rows = useMemo(() => {
    if (!products) return [];
    const stats = new Map((data?.products ?? []).map((s) => [s.id, s]));
    let list = products.map((p) => {
      const s = stats.get(p.id);
      return { p, cover: s ? coverDays(s, data!.days) : Infinity };
    });
    if (filter === "low") list = list.filter(({ p, cover }) => p.stock > 0 && ((p.minStock > 0 && p.stock <= p.minStock) || cover < 7));
    if (filter === "out") list = list.filter(({ p }) => p.stock <= 0);
    if (query.trim()) {
      const keep = new Set(rankProducts(list.map((x) => x.p), query, 500).map((p) => p.id));
      list = list.filter(({ p }) => keep.has(p.id));
    }
    return list.sort((a, b) => a.cover - b.cover);
  }, [products, data, filter, query]);

  const counts = useMemo(() => {
    const list = products ?? [];
    return {
      out: list.filter((p) => p.stock <= 0).length,
      low: list.filter((p) => p.stock > 0 && p.minStock > 0 && p.stock <= p.minStock).length,
    };
  }, [products]);

  return (
    <div className="grid cols-12">
      <section className="ledger span-12" style={{ gridTemplateColumns: "repeat(3, minmax(0,1fr))" }}>
        <div className="ledger-cell">
          <div className="ledger-label">{t.inventory.value}</div>
          <div className="ledger-value num">{money(data?.inventoryValue ?? 0)}</div>
          <div className="ledger-sub">{num(products?.length ?? 0)} {t.nav.products}</div>
        </div>
        <div className="ledger-cell">
          <div className="ledger-label">{t.inventory.low}</div>
          <div className="ledger-value num" style={{ color: counts.low ? "var(--warn)" : undefined }}>
            {num(counts.low)}
          </div>
        </div>
        <div className="ledger-cell">
          <div className="ledger-label">{t.inventory.out}</div>
          <div className="ledger-value num" style={{ color: counts.out ? "var(--bad)" : undefined }}>
            {num(counts.out)}
          </div>
        </div>
      </section>

      <div className="span-8">
        <div className="toolbar">
          <div className="seg" role="group">
            {(["all", "low", "out"] as const).map((f) => (
              <button key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>
                {f === "all" ? t.inventory.allProducts : f === "low" ? t.inventory.low : t.inventory.out}
              </button>
            ))}
          </div>
          <div className="search">
            <Search size={16} />
            <input className="input" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t.common.search} />
          </div>
          <button className="btn" onClick={() => navigate("purchases", { suggest: "1" })}>
            {t.purchases.suggested}
          </button>
        </div>
        <section className="panel">
          {rows.length ? (
            <div className="table-wrap" style={{ maxHeight: "calc(100vh - 330px)" }}>
              <table className="data">
                <thead>
                  <tr>
                    <th>{t.common.name}</th>
                    <th>{t.common.category}</th>
                    <th className="end">{t.common.stock}</th>
                    <th className="end">{t.products.minStock}</th>
                    <th className="end">{t.inventory.cover}</th>
                    <th className="end">{t.inventory.value}</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map(({ p, cover }) => (
                    <tr key={p.id}>
                      <td>{p.name}</td>
                      <td className="muted">{p.category}</td>
                      <td className="end">
                        <span className={`pill ${p.stock <= 0 ? "bad" : p.minStock && p.stock <= p.minStock ? "warn" : ""}`}>
                          <span className="num">{num(p.stock, 2)}</span>
                        </span>
                      </td>
                      <td className="end num">{num(p.minStock)}</td>
                      <td className="end num">
                        {p.stock <= 0 ? "—" : Number.isFinite(cover) ? <span style={{ color: cover < 7 ? "var(--bad)" : undefined }}>{num(cover, 1)}</span> : "∞"}
                      </td>
                      <td className="end num">{money(Math.max(p.stock, 0) * p.cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty text={products ? t.common.none : t.common.loading} />
          )}
        </section>
      </div>

      <Panel className="span-4" title={t.inventory.moves}>
        <div style={{ maxHeight: "calc(100vh - 300px)", overflowY: "auto" }}>
          {(moves ?? []).map((m) => (
            <div key={m.id} style={{ display: "flex", gap: 10, padding: "8px 0", borderBottom: "1px solid var(--line)" }}>
              <span className={`num`} style={{ minWidth: 54, fontWeight: 600, color: m.delta > 0 ? "var(--good)" : "var(--bad)" }}>
                {m.delta > 0 ? "+" : "−"}
                {num(Math.abs(m.delta), 2)}
              </span>
              <span style={{ flex: 1, minWidth: 0 }}>
                <span style={{ display: "block" }}>{m.productName}</span>
                <span className="faint" style={{ fontSize: 12 }}>
                  {t.inventory.reasons[m.reason] ?? m.reason} — {dateTime(m.createdAt, lang)}
                </span>
              </span>
            </div>
          ))}
          {!moves?.length && <Empty text={t.common.none} />}
        </div>
      </Panel>
    </div>
  );
}
