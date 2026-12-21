import { useMemo } from "react";
import { ArrowLeft, ArrowRight, Sparkles } from "lucide-react";
import { useApp, useLoad } from "../app/store";
import { backend } from "../api/backend";
import { analyze } from "../../shared/insights";
import { Delta, Empty, Panel } from "../components/ui";
import { HourHeat, InOutBars, RankBars, SalesTrend, SplitBar } from "../components/charts";
import { KindIcon } from "./Insights";

export function Dashboard() {
  const { t, lang, range, money, num, navigate, dir } = useApp();
  const { data, loading } = useLoad(() => backend.analytics.dataset(range), [range.from, range.to]);
  const recs = useMemo(() => (data ? analyze(data, lang).slice(0, 3) : []), [data, lang]);
  const Arrow = dir === "rtl" ? ArrowLeft : ArrowRight;

  if (!data) return <div className="empty">{loading ? t.common.loading : t.common.none}</div>;
  const k = data.kpis;
  const p = data.prevKpis;
  const margin = k.revenue ? (k.grossProfit / k.revenue) * 100 : 0;
  const top = data.products.filter((s) => s.qty > 0).slice(0, 8);
  const maxRevenue = Math.max(...top.map((s) => s.revenue), 1);

  return (
    <div className="grid" style={{ opacity: loading ? 0.6 : 1, transition: "opacity .2s" }}>
      <section className="ledger" aria-label={t.nav.dashboard}>
        <Cell label={t.kpi.revenue} value={money(k.revenue)} delta={<Delta now={k.revenue} before={p.revenue} />} sub={`${num(k.orders)} ${t.kpi.orders}`} />
        <Cell label={t.kpi.grossProfit} value={money(k.grossProfit)} delta={<Delta now={k.grossProfit} before={p.grossProfit} />} sub={`${t.kpi.margin} ${num(margin, 1)}%`} />
        <Cell label={t.kpi.avgTicket} value={money(k.avgTicket)} delta={<Delta now={k.avgTicket} before={p.avgTicket} />} sub={`${num(k.items)} ${t.kpi.items}`} />
        <Cell label={t.kpi.moneyOut} value={money(k.moneyOut)} delta={<Delta now={k.moneyOut} before={p.moneyOut} invert />} sub={`${t.dash.purchases} ${money(k.purchases, true)} + ${t.dash.expenses} ${money(k.expenses, true)}`} />
        <Cell label={t.kpi.net} value={money(k.net)} delta={<Delta now={k.net} before={p.net} />} sub={`${t.kpi.inventoryValue} ${money(data.inventoryValue, true)}`} />
      </section>

      <div className="grid cols-12">
        <Panel className="span-8" title={t.dash.salesTrend} actions={<span className="faint" style={{ fontSize: 12 }}>{t.range.vsPrevious}: <Delta now={k.revenue} before={p.revenue} /></span>}>
          <SalesTrend data={data.daily} />
        </Panel>
        <section className="panel span-4" style={{ borderColor: "var(--ai-line)", display: "flex", flexDirection: "column" }}>
          <div className="panel-head">
            <span className="kind-icon">
              <Sparkles size={15} />
            </span>
            <h3>{t.dash.aiPicks}</h3>
          </div>
          <div style={{ flex: 1 }}>
            {recs.map((r) => (
              <button
                key={r.id}
                onClick={() => navigate(r.link?.page ?? "insights", r.link?.params)}
                style={{ display: "flex", gap: 10, padding: "12px 16px", border: 0, borderTop: "1px solid var(--line)", background: "none", width: "100%", textAlign: "start" }}
              >
                <KindIcon kind={r.kind} />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ display: "block", fontWeight: 600 }}>{r.title}</span>
                  <span className="muted" style={{ display: "block", fontSize: 13, marginTop: 2 }}>
                    {r.action}
                  </span>
                  {r.impact > 0 && (
                    <span style={{ display: "block", fontSize: 12, marginTop: 4, color: "var(--good)" }}>
                      +{money(r.impact)} / {lang === "ar" ? "شهر" : "month"}
                    </span>
                  )}
                </span>
              </button>
            ))}
          </div>
          <button className="btn ghost" style={{ margin: 10, alignSelf: "flex-start", color: "var(--ai)" }} onClick={() => navigate("insights")}>
            {t.dash.seeAll} <Arrow size={15} />
          </button>
        </section>

        <Panel className="span-6" title={t.dash.inOut}>
          <InOutBars data={data.daily} />
        </Panel>
        <Panel className="span-6" title={t.dash.hours}>
          <HourHeat cells={data.hourly} />
        </Panel>

        <Panel className="span-7" title={t.dash.topProducts} actions={<button className="btn ghost" onClick={() => navigate("products")}>{t.nav.products}</button>}>
          {top.length ? (
            <div className="table-wrap">
              <table className="data">
                <thead>
                  <tr>
                    <th>{t.common.name}</th>
                    <th className="end">{t.common.qty}</th>
                    <th>{t.kpi.revenue}</th>
                    <th className="end">{t.dash.profit}</th>
                    <th className="end">{t.common.stock}</th>
                  </tr>
                </thead>
                <tbody>
                  {top.map((s) => (
                    <tr key={s.id}>
                      <td>
                        {s.name}
                        <div className="faint" style={{ fontSize: 12 }}>
                          {s.category}
                        </div>
                      </td>
                      <td className="end num">{num(s.qty, 2)}</td>
                      <td style={{ minWidth: 170 }}>
                        <div className="bar-cell">
                          <span className="num" style={{ minWidth: 84 }}>{money(s.revenue)}</span>
                          <div className="track">
                            <div className="fill" style={{ width: `${(s.revenue / maxRevenue) * 100}%` }} />
                          </div>
                        </div>
                      </td>
                      <td className="end num">{money(s.profit)}</td>
                      <td className="end">
                        <span className={`pill ${s.stock <= 0 ? "bad" : s.minStock && s.stock <= s.minStock ? "warn" : ""}`}>
                          <span className="num">{num(s.stock)}</span>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty text={t.common.none} />
          )}
        </Panel>
        <div className="span-5 grid" style={{ alignContent: "start" }}>
          <Panel title={t.dash.categories}>
            <RankBars rows={data.categories.slice(0, 7).map((c) => ({ label: c.category, value: c.revenue }))} />
          </Panel>
          <Panel title={t.dash.payments}>
            <SplitBar
              parts={[
                { label: t.dash.cash, value: data.payments.cash, color: "var(--series-1)" },
                { label: t.dash.card, value: data.payments.card, color: "var(--series-2)" },
              ]}
            />
          </Panel>
        </div>
      </div>
    </div>
  );
}

function Cell({ label, value, delta, sub }: { label: string; value: string; delta: React.ReactNode; sub: string }) {
  return (
    <div className="ledger-cell">
      <div className="ledger-label">{label}</div>
      <div className="ledger-value num">{value}</div>
      <div className="ledger-sub">
        {delta}
        <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{sub}</span>
      </div>
    </div>
  );
}
