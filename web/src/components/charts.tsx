import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { DailyPoint, HourCell } from "../../shared/types";
import { useApp } from "../app/store";
import { shortDate } from "../app/dates";

const axis = { stroke: "var(--ink-3)", fontSize: 11, tickLine: false, axisLine: false } as const;

/** Axis ticks carry no currency; the panel title and the tooltip do. */
function useAxisMoney() {
  const { lang } = useApp();
  const format = new Intl.NumberFormat(lang === "ar" ? "ar-EG" : "en-US", { notation: "compact", maximumFractionDigits: 1 });
  return (v: number) => format.format(v / 100);
}

interface TipProps {
  active?: boolean;
  label?: string;
  payload?: { name: string; value: number; color: string; dataKey: string }[];
}

function MoneyTip({ active, label, payload, names }: TipProps & { names: Record<string, string> }) {
  const { money, lang } = useApp();
  if (!active || !payload?.length) return null;
  return (
    <div className="tip">
      <div className="tip-title">{label ? shortDate(label, lang) : ""}</div>
      {payload.map((p) => (
        <div key={p.dataKey} className="tip-row">
          <span>
            <i style={{ background: p.color }} />
            {names[p.dataKey] ?? p.name}
          </span>
          <b className="num">{money(p.value)}</b>
        </div>
      ))}
    </div>
  );
}

/** One series, so no legend: the panel title names it. */
export function SalesTrend({ data }: { data: DailyPoint[] }) {
  const { t, lang, dir } = useApp();
  const fmt = useAxisMoney();
  return (
    <div className="chart-box tall" dir="ltr">
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 10, right: 8, left: 0, bottom: 0 }}>
          <defs>
            <linearGradient id="salesFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--series-1)" stopOpacity={0.22} />
              <stop offset="100%" stopColor="var(--series-1)" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid vertical={false} stroke="var(--line)" />
          <XAxis dataKey="day" {...axis} tickFormatter={(d) => shortDate(d, lang)} minTickGap={24} reversed={dir === "rtl"} />
          <YAxis {...axis} tickFormatter={fmt} width={62} orientation={dir === "rtl" ? "right" : "left"} />
          <Tooltip content={<MoneyTip names={{ revenue: t.kpi.revenue, profit: t.dash.profit }} />} cursor={{ stroke: "var(--line-strong)" }} />
          <Area type="monotone" dataKey="revenue" stroke="var(--series-1)" strokeWidth={2} fill="url(#salesFill)" activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--panel)" }} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Money in against money out, side by side per day (or per week on long ranges). */
export function InOutBars({ data }: { data: DailyPoint[] }) {
  const { t, lang, dir } = useApp();
  const fmt = useAxisMoney();
  const buckets = data.length > 45 ? weekly(data) : data;
  const rows = buckets.map((d) => ({ day: d.day, in: d.revenue, out: d.purchases + d.expenses }));
  return (
    <>
      <div className="legend" style={{ marginBottom: 6 }}>
        <span>
          <i style={{ background: "var(--series-in)" }} />
          {t.kpi.moneyIn}
        </span>
        <span>
          <i style={{ background: "var(--series-out)" }} />
          {t.kpi.moneyOut}
        </span>
      </div>
      <div className="chart-box" dir="ltr">
        <ResponsiveContainer>
          <BarChart data={rows} margin={{ top: 6, right: 8, left: 0, bottom: 0 }} barGap={2} barCategoryGap="22%">
            <CartesianGrid vertical={false} stroke="var(--line)" />
            <XAxis dataKey="day" {...axis} tickFormatter={(d) => shortDate(d, lang)} minTickGap={20} reversed={dir === "rtl"} />
            <YAxis {...axis} tickFormatter={fmt} width={62} orientation={dir === "rtl" ? "right" : "left"} />
            <Tooltip content={<MoneyTip names={{ in: t.kpi.moneyIn, out: t.kpi.moneyOut }} />} cursor={{ fill: "var(--panel-3)", opacity: 0.6 }} />
            <Bar dataKey="in" fill="var(--series-in)" radius={[4, 4, 0, 0]} maxBarSize={18} />
            <Bar dataKey="out" fill="var(--series-out)" radius={[4, 4, 0, 0]} maxBarSize={18} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}

function weekly(data: DailyPoint[]): DailyPoint[] {
  const out: DailyPoint[] = [];
  for (let i = 0; i < data.length; i += 7) {
    const slice = data.slice(i, i + 7);
    out.push(
      slice.reduce(
        (acc, d) => ({
          ...acc,
          revenue: acc.revenue + d.revenue,
          orders: acc.orders + d.orders,
          profit: acc.profit + d.profit,
          purchases: acc.purchases + d.purchases,
          expenses: acc.expenses + d.expenses,
        }),
        { day: slice[0].day, revenue: 0, orders: 0, profit: 0, purchases: 0, expenses: 0 },
      ),
    );
  }
  return out;
}

/** Weekday × hour heatmap on one sequential ramp. */
export function HourHeat({ cells }: { cells: HourCell[] }) {
  const { t, money, num } = useApp();
  const active = cells.filter((c) => c.orders > 0);
  if (!active.length) return <div className="empty">{t.common.none}</div>;
  const hours = active.map((c) => c.hour);
  const first = Math.min(...hours);
  const last = Math.max(...hours);
  const span = Array.from({ length: last - first + 1 }, (_, i) => first + i);
  const max = Math.max(...active.map((c) => c.revenue));
  const lookup = new Map(cells.map((c) => [`${c.weekday}:${c.hour}`, c]));
  const order = [6, 0, 1, 2, 3, 4, 5]; // Saturday first
  const step = (v: number) => (v <= 0 ? 0 : Math.min(4, Math.ceil((v / max) * 4)));
  return (
    <div>
      <div className="heat" style={{ ["--cols" as string]: span.length }} role="table" aria-label={t.dash.hours}>
        <span />
        {span.map((h) => (
          <span key={h} className="heat-hour num">
            {h % 3 === 0 ? h : ""}
          </span>
        ))}
        {order.map((d) => (
          <div key={d} style={{ display: "contents" }} role="row">
            <span className="heat-label">{t.weekdays[d]}</span>
            {span.map((h) => {
              const c = lookup.get(`${d}:${h}`);
              const level = step(c?.revenue ?? 0);
              return (
                <span
                  key={h}
                  className="heat-cell"
                  role="cell"
                  style={{ background: `var(--heat-${level})` }}
                  title={`${t.weekdays[d]} ${h}:00 — ${money(c?.revenue ?? 0)} · ${num(c?.orders ?? 0)} ${t.kpi.orders}`}
                />
              );
            })}
          </div>
        ))}
      </div>
      <div className="faint" style={{ fontSize: 12, marginTop: 8 }}>
        {t.dash.hourTip}
      </div>
    </div>
  );
}

/** Horizontal ranked bars drawn in HTML so long Arabic names wrap and align properly. */
export function RankBars({ rows, valueLabel }: { rows: { label: string; value: number; sub?: string }[]; valueLabel?: (v: number) => string }) {
  const { money } = useApp();
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <div style={{ display: "grid", gap: 10 }}>
      {rows.map((r) => (
        <div key={r.label}>
          <div style={{ display: "flex", justifyContent: "space-between", gap: 10, fontSize: 13 }}>
            <span>{r.label}</span>
            <span className="num" style={{ fontWeight: 600 }}>
              {valueLabel ? valueLabel(r.value) : money(r.value)}
              {r.sub && <span className="faint" style={{ fontWeight: 400, marginInlineStart: 6 }}>{r.sub}</span>}
            </span>
          </div>
          <div className="bar-cell" style={{ marginTop: 4 }}>
            <div className="track">
              <div className="fill" style={{ width: `${(r.value / max) * 100}%`, background: "var(--series-1)" }} />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

export function SplitBar({ parts }: { parts: { label: string; value: number; color: string }[] }) {
  const { money, num } = useApp();
  const total = parts.reduce((s, p) => s + p.value, 0) || 1;
  return (
    <div>
      <div className="stack">
        {parts.map((p) => (
          <div key={p.label} style={{ width: `${(p.value / total) * 100}%`, background: p.color }} title={`${p.label}: ${money(p.value)}`} />
        ))}
      </div>
      <div className="legend" style={{ marginTop: 10, flexWrap: "wrap" }}>
        {parts.map((p) => (
          <span key={p.label}>
            <i style={{ background: p.color }} />
            {p.label} <b className="num">{num((p.value / total) * 100)}%</b> <span className="faint num">{money(p.value)}</span>
          </span>
        ))}
      </div>
    </div>
  );
}
