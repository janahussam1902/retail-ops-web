import { useEffect, useMemo, useState } from "react";
import { Plus, Sparkles, Trash2, Truck } from "lucide-react";
import type { Product } from "../../shared/types";
import { useApp, useLoad } from "../app/store";
import { backend } from "../api/backend";
import { rankProducts } from "../../shared/search";
import { dateTime, presetRange } from "../app/dates";
import { Empty, Field, Modal, fromMinor, toMinor, uid } from "../components/ui";

export function Purchases() {
  const { t, range, money, num, lang, params } = useApp();
  const [open, setOpen] = useState(false);
  const { data } = useLoad(() => backend.purchases.list(range), [range.from, range.to]);
  useEffect(() => {
    if (params.suggest) setOpen(true);
  }, [params.suggest]);
  const total = (data ?? []).reduce((s, p) => s + p.total, 0);
  return (
    <>
      <div className="toolbar">
        <span className="muted">
          {t.common.total}: <b className="num" style={{ color: "var(--ink)" }}>{money(total)}</b>
        </span>
        <div style={{ flex: 1 }} />
        <button className="btn primary" onClick={() => setOpen(true)}>
          <Truck size={16} />
          {t.purchases.new}
        </button>
      </div>
      <section className="panel">
        {data?.length ? (
          <table className="data">
            <thead>
              <tr>
                <th>#</th>
                <th>{t.common.date}</th>
                <th>{t.purchases.supplier}</th>
                <th className="end">{t.purchases.lines}</th>
                <th className="end">{t.common.total}</th>
              </tr>
            </thead>
            <tbody>
              {data.map((p) => (
                <tr key={p.id}>
                  <td className="num">{p.ref}</td>
                  <td>{dateTime(p.createdAt, lang)}</td>
                  <td>{p.supplier || "—"}</td>
                  <td className="end num">{num(p.lineCount)}</td>
                  <td className="end num">{money(p.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <Empty icon={<Truck size={28} />} text={data ? t.common.none : t.common.loading} />
        )}
      </section>
      {open && <ReceiveForm onClose={() => setOpen(false)} suggest={Boolean(params.suggest)} />}
    </>
  );
}

interface Line {
  product: Product;
  qty: string;
  cost: string;
}

function ReceiveForm({ onClose, suggest }: { onClose(): void; suggest: boolean }) {
  const { t, money, num, fail, toast, bumpData } = useApp();
  const { data: products } = useLoad(() => backend.products.list(), []);
  const month = presetRange("30d");
  const { data: stats } = useLoad(() => backend.analytics.dataset(month), [month.from]);
  const [supplier, setSupplier] = useState("");
  const [lines, setLines] = useState<Line[]>([]);
  const [query, setQuery] = useState("");
  const [reference] = useState(uid);

  // enough for three weeks at the last 30 days' pace
  const suggestions = useMemo(() => {
    if (!stats || !products) return [];
    const byId = new Map(products.map((p) => [p.id, p]));
    return stats.products
      .map((s) => ({ s, need: Math.ceil((s.qty / stats.days) * 21 - Math.max(s.stock, 0)) }))
      .filter((x) => x.need > 0 && x.s.qty > 0 && byId.has(x.s.id))
      .sort((a, b) => b.s.revenue - a.s.revenue)
      .slice(0, 25)
      .map((x) => ({ product: byId.get(x.s.id)!, need: x.need }));
  }, [stats, products]);

  const fill = () =>
    setLines(suggestions.map((x) => ({ product: x.product, qty: String(x.need), cost: fromMinor(x.product.cost) })));
  useEffect(() => {
    if (suggest && suggestions.length && !lines.length) fill();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [suggest, suggestions.length]);

  const matches = query.trim() ? rankProducts(products ?? [], query, 6) : [];
  const total = lines.reduce((s, l) => s + Math.round((Number(l.qty) || 0) * toMinor(l.cost)), 0);
  const save = async () => {
    try {
      await backend.purchases.create({
        supplier,
        clientReference: reference,
        lines: lines.filter((l) => Number(l.qty) > 0).map((l) => ({ productId: l.product.id, qty: Number(l.qty), unitCost: toMinor(l.cost) })),
      });
      toast(t.purchases.saved);
      bumpData();
      onClose();
    } catch (error) {
      fail(error);
    }
  };

  return (
    <Modal
      wide
      title={t.purchases.new}
      onClose={onClose}
      footer={
        <>
          <span style={{ marginInlineEnd: "auto", fontWeight: 600 }} className="num">
            {t.common.total}: {money(total)}
          </span>
          <button className="btn" onClick={onClose}>
            {t.common.cancel}
          </button>
          <button className="btn primary" disabled={!lines.length} onClick={() => void save()}>
            {t.common.save}
          </button>
        </>
      }
    >
      <div className="form-grid">
        <Field label={t.purchases.supplier}>
          <input className="input" value={supplier} onChange={(e) => setSupplier(e.target.value)} />
        </Field>
        <Field label={t.purchases.addLine}>
          <div style={{ position: "relative" }}>
            <input className="input" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t.common.search} />
            {matches.length > 0 && (
              <div className="panel" style={{ position: "absolute", insetInline: 0, top: 40, zIndex: 5, boxShadow: "var(--shadow)" }}>
                {matches.map((p) => (
                  <button
                    key={p.id}
                    className="nav-item"
                    onClick={() => {
                      if (!lines.some((l) => l.product.id === p.id)) setLines([...lines, { product: p, qty: "1", cost: fromMinor(p.cost) }]);
                      setQuery("");
                    }}
                  >
                    <Plus size={14} /> {p.name}
                  </button>
                ))}
              </div>
            )}
          </div>
        </Field>
      </div>
      {suggestions.length > 0 && (
        <div className="ai-banner" style={{ marginBottom: 0 }}>
          <span className="kind-icon">
            <Sparkles size={15} />
          </span>
          <div style={{ flex: 1 }}>
            <b>{t.purchases.suggested}</b>
            <div className="muted" style={{ fontSize: 13 }}>
              {t.purchases.suggestHint} ({num(suggestions.length)})
            </div>
          </div>
          <button className="btn ai" onClick={fill}>
            {t.purchases.useSuggestion}
          </button>
        </div>
      )}
      {lines.length > 0 && (
        <table className="data">
          <thead>
            <tr>
              <th>{t.common.name}</th>
              <th>{t.common.qty}</th>
              <th>{t.purchases.unitCost}</th>
              <th className="end">{t.common.total}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {lines.map((l, i) => (
              <tr key={l.product.id}>
                <td>{l.product.name}</td>
                <td>
                  <input className="input num" style={{ width: 90 }} value={l.qty} inputMode="decimal" onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, qty: e.target.value } : x)))} />
                </td>
                <td>
                  <input className="input num" style={{ width: 110 }} value={l.cost} inputMode="decimal" onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, cost: e.target.value } : x)))} />
                </td>
                <td className="end num">{money(Math.round((Number(l.qty) || 0) * toMinor(l.cost)))}</td>
                <td className="end">
                  <button className="icon-btn" style={{ display: "inline-grid" }} onClick={() => setLines(lines.filter((_, j) => j !== i))} aria-label={t.common.delete}>
                    <Trash2 size={14} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Modal>
  );
}
