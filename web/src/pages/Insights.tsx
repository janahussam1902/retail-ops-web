import { useEffect, useMemo, useState } from "react";
import { Boxes, Clock, Coins, Layers, Package, Sparkles, Tag, TrendingUp, Users } from "lucide-react";
import type { Recommendation } from "../../shared/types";
import { useApp, useLoad } from "../app/store";
import { backend } from "../api/backend";
import { analyze } from "../../shared/insights";
import { Empty } from "../components/ui";

const ICONS: Record<string, typeof Sparkles> = {
  growth: TrendingUp,
  stock: Boxes,
  pricing: Tag,
  bundle: Layers,
  timing: Clock,
  cost: Coins,
  product: Package,
  customer: Users,
};

export function KindIcon({ kind }: { kind: string }) {
  const Icon = ICONS[kind] ?? Sparkles;
  return (
    <span className="kind-icon" aria-hidden>
      <Icon size={15} />
    </span>
  );
}

// Gemini's reading of a period is kept for the session so switching screens doesn't re-ask
const deepCache = new Map<string, Recommendation[]>();

export function Insights() {
  const { t, lang, range, money, num, navigate, online, settings, fail } = useApp();
  const { data, loading } = useLoad(() => backend.analytics.dataset(range), [range.from, range.to]);
  const local = useMemo(() => (data ? analyze(data, lang) : []), [data, lang]);
  const key = `${range.from}|${range.to}|${lang}`;
  const [deep, setDeep] = useState<Recommendation[] | null>(() => deepCache.get(key) ?? null);
  const [running, setRunning] = useState(false);
  useEffect(() => {
    setDeep(deepCache.get(key) ?? null);
  }, [key]);

  const canDeep = online && Boolean(settings?.aiConfigured);
  const runDeep = async () => {
    if (!data) return;
    setRunning(true);
    try {
      const result = await backend.ai.recommend(data, local, lang);
      deepCache.set(key, result);
      setDeep(result);
    } catch (error) {
      fail(error);
    } finally {
      setRunning(false);
    }
  };

  const list = deep ?? local;
  const total = list.reduce((s, r) => s + r.impact, 0);

  return (
    <div style={{ maxWidth: 1080 }}>
      <div className="ai-banner">
        <span className="kind-icon">
          <Sparkles size={16} />
        </span>
        <div style={{ flex: 1 }}>
          <div style={{ fontWeight: 600 }}>{deep ? t.insights.deepDone : t.insights.local}</div>
          <div className="muted" style={{ fontSize: 13 }}>
            {!online ? t.insights.offlineNote : !settings?.aiConfigured ? t.insights.needsKey : t.insights.subtitle}
          </div>
        </div>
        {total > 0 && (
          <div style={{ textAlign: "end" }}>
            <div className="faint" style={{ fontSize: 12 }}>
              {t.insights.impact}
            </div>
            <div className="num" style={{ fontSize: 20, fontWeight: 700, color: "var(--good)" }}>
              +{money(total)}
            </div>
          </div>
        )}
        <button className="btn ai" onClick={() => (canDeep ? void runDeep() : navigate("settings"))} disabled={running || !data}>
          <Sparkles size={15} />
          {running ? t.insights.deepRunning : t.insights.deep}
        </button>
      </div>

      <section className="panel" style={{ opacity: loading || running ? 0.6 : 1 }}>
        {!list.length && <Empty text={loading ? t.common.loading : t.common.none} />}
        {list.map((r) => (
          <article key={r.id} className="rec">
            <div className="rec-title">
              <KindIcon kind={r.kind} />
              {r.title}
            </div>
            <div className="rec-why">{r.why}</div>
            <div className="rec-do">
              <b>{t.insights.doThis}</b>
              <span>{r.action}</span>
            </div>
            <div className="rec-side">
              {r.impact > 0 && (
                <>
                  <span className="faint" style={{ fontSize: 12 }}>
                    {t.insights.impact}
                  </span>
                  <span className="rec-impact num">+{money(r.impact)}</span>
                </>
              )}
              <span className="faint" style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 6 }}>
                {t.insights.confidence}
                <span className="conf" title={`${num(r.confidence * 100)}%`}>
                  <i style={{ width: `${r.confidence * 100}%` }} />
                </span>
              </span>
              {r.link && (
                <button className="btn" style={{ height: 30 }} onClick={() => navigate(r.link!.page, r.link!.params)}>
                  {t.insights.open}
                </button>
              )}
            </div>
          </article>
        ))}
      </section>
    </div>
  );
}
