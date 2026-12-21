import { useEffect, useMemo, useRef, useState } from "react";
import { Minus, Plus, Printer, Receipt, ScanLine, Trash2 } from "lucide-react";
import type { Product, Sale, Shift } from "../../shared/types";
import { useApp, useLoad } from "../app/store";
import { backend } from "../api/backend";
import { rankProducts } from "../../shared/search";
import { Empty, Modal, fromMinor, toMinor, uid } from "../components/ui";
import { dateTime, presetRange } from "../app/dates";

export function Pos() {
  const app = useApp();
  const { t, money, cart, addToCart, setCartQty, clearCart, fail, toast, bumpData } = app;
  const { data: products } = useLoad(() => backend.products.list(), []);
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [discount, setDiscount] = useState("");
  const [cash, setCash] = useState("");
  const [card, setCard] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<Sale | null>(null);
  const [history, setHistory] = useState(false);
  const scan = useRef<HTMLInputElement>(null);
  const reference = useRef(uid());
  const shifts = backend.shifts;
  const shift = useLoad<Shift | null>(() => (shifts ? shifts.current() : Promise.resolve(null)), []);
  const needsShift = Boolean(shifts) && !shift.loading && !shift.data;

  useEffect(() => {
    scan.current?.focus();
  }, []);

  const categories = useMemo(() => [...new Set((products ?? []).map((p) => p.category).filter(Boolean))], [products]);
  const visible = useMemo(() => {
    let list = products ?? [];
    if (category) list = list.filter((p) => p.category === category);
    return query.trim() ? rankProducts(list, query, 60) : list.slice(0, 120);
  }, [products, query, category]);

  const subtotal = cart.reduce((s, l) => s + Math.round(l.product.price * l.qty), 0);
  const discountMinor = Math.min(toMinor(discount || 0), subtotal);
  const total = subtotal - discountMinor;
  const paid = toMinor(cash || 0) + toMinor(card || 0);
  const change = Math.max(paid - total, 0);
  const cashValue = cash === "" && card === "" ? total : toMinor(cash || 0);

  const onScan = async (e: React.FormEvent) => {
    e.preventDefault();
    const code = query.trim();
    if (!code) return;
    const exact = await backend.products.byBarcode(code).catch(() => null);
    const hit = exact ?? (visible.length === 1 ? visible[0] : null);
    if (hit) {
      addToCart(hit);
      setQuery("");
    }
  };

  const complete = async () => {
    if (!cart.length) return;
    setBusy(true);
    try {
      const sale = await backend.sales.create({
        lines: cart.map((l) => ({ productId: l.product.id, qty: l.qty })),
        discount: discountMinor,
        paidCash: cash === "" && card === "" ? total : toMinor(cash || 0),
        paidCard: toMinor(card || 0),
        clientReference: reference.current,
      });
      reference.current = uid();
      setDone(sale);
      clearCart();
      setDiscount("");
      setCash("");
      setCard("");
      bumpData();
      toast(t.pos.paid);
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "F9" || (e.ctrlKey && e.key === "Enter")) {
        e.preventDefault();
        void complete();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <div className="pos">
      <div className="pos-left">
        <form onSubmit={onScan} className="search" style={{ maxWidth: "none", flex: "none" }}>
          <ScanLine size={18} />
          <input ref={scan} className="input scan" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t.pos.scan} aria-label={t.pos.scan} />
        </form>
        <div className="cats">
          <button className="chip" aria-pressed={!category} style={!category ? { borderColor: "var(--brand)", color: "var(--brand)" } : undefined} onClick={() => setCategory("")}>
            {t.common.all}
          </button>
          {categories.map((c) => (
            <button key={c} className="chip" style={category === c ? { borderColor: "var(--brand)", color: "var(--brand)" } : undefined} onClick={() => setCategory(c === category ? "" : c)}>
              {c}
            </button>
          ))}
        </div>
        <div className="tiles">
          {visible.map((p) => (
            <ProductTile key={p.id} product={p} onPick={() => addToCart(p)} />
          ))}
          {products && !visible.length && <Empty text={t.common.none} />}
        </div>
      </div>

      <section className="panel cart">
        {shifts && <ShiftControls shift={shift.data} onChange={shift.reload} />}
        <div className="panel-head">
          <h3>{t.pos.cart}</h3>
          <button className="btn ghost" onClick={() => setHistory(true)}>
            <Receipt size={15} />
            {t.pos.recent}
          </button>
          {cart.length > 0 && (
            <button className="btn ghost danger" onClick={clearCart} aria-label={t.pos.clear}>
              <Trash2 size={15} />
            </button>
          )}
        </div>
        <div className="cart-lines">
          {!cart.length && <Empty text={t.pos.empty} />}
          {cart.map((line) => (
            <div key={line.product.id} className="cart-line">
              <div style={{ minWidth: 0 }}>
                <div style={{ fontWeight: 500 }}>{line.product.name}</div>
                <div className="faint num" style={{ fontSize: 12 }}>
                  {money(line.product.price)}
                </div>
              </div>
              <div className="qty">
                <button onClick={() => setCartQty(line.product.id, line.qty - 1)} aria-label="-">
                  <Minus size={14} />
                </button>
                <input
                  className="num"
                  value={line.qty}
                  inputMode="decimal"
                  onChange={(e) => {
                    const v = Number(e.target.value);
                    if (Number.isFinite(v)) setCartQty(line.product.id, v);
                  }}
                  aria-label={t.common.qty}
                />
                <button onClick={() => setCartQty(line.product.id, line.qty + 1)} aria-label="+">
                  <Plus size={14} />
                </button>
              </div>
              <div className="num" style={{ fontWeight: 600, minWidth: 80, textAlign: "end" }}>
                {money(Math.round(line.product.price * line.qty))}
              </div>
            </div>
          ))}
        </div>
        <div className="totals">
          <div className="totals-row muted">
            <span>{t.pos.subtotal}</span>
            <span className="num">{money(subtotal)}</span>
          </div>
          {backend.runtime === "desktop" && (
          <div className="totals-row">
            <span className="muted">{t.pos.discount}</span>
            <input className="input num" style={{ width: 120, height: 32 }} inputMode="decimal" value={discount} onChange={(e) => setDiscount(e.target.value)} placeholder="0" aria-label={t.pos.discount} />
          </div>
          )}
          <div className="totals-row">
            <span>{t.pos.total}</span>
            <span className="grand num">{money(total)}</span>
          </div>
          <div className="pay-grid">
            <label className="field">
              <span>{t.pos.cash}</span>
              <input className="input num" inputMode="decimal" value={cash} placeholder={fromMinor(cashValue)} onChange={(e) => setCash(e.target.value)} />
            </label>
            <label className="field">
              <span>{t.pos.card}</span>
              <input className="input num" inputMode="decimal" value={card} placeholder="0" onChange={(e) => setCard(e.target.value)} />
            </label>
          </div>
          {paid > total && (
            <div className="totals-row" style={{ color: "var(--good)", fontWeight: 600 }}>
              <span>{t.pos.change}</span>
              <span className="num">{money(change)}</span>
            </div>
          )}
          <button className="btn primary big" onClick={() => void complete()} disabled={busy || !cart.length || needsShift} style={{ justifyContent: "center" }}>
            {t.pos.pay}
            <span className="kbd" style={{ color: "inherit", borderColor: "currentColor", opacity: 0.7 }}>
              F9
            </span>
          </button>
        </div>
      </section>

      {done && (
        <Modal
          title={t.pos.receipt}
          onClose={() => {
            setDone(null);
            scan.current?.focus();
          }}
          footer={
            <>
              <button className="btn" onClick={() => window.print()}>
                <Printer size={15} />
                {t.pos.print}
              </button>
              <button
                className="btn primary"
                onClick={() => {
                  setDone(null);
                  scan.current?.focus();
                }}
              >
                {t.pos.newSale}
              </button>
            </>
          }
        >
          <ReceiptView sale={done} />
        </Modal>
      )}
      {history && <SalesHistory onClose={() => setHistory(false)} />}
    </div>
  );
}

function ProductTile({ product, onPick }: { product: Product; onPick(): void }) {
  const { t, money, num } = useApp();
  const out = product.stock <= 0;
  const low = !out && product.minStock > 0 && product.stock <= product.minStock;
  return (
    <button className="tile" onClick={onPick}>
      <span className="tile-name">{product.name}</span>
      <span className="faint" style={{ fontSize: 12 }}>
        {product.category}
      </span>
      <span className="tile-foot">
        <span className="tile-price num">{money(product.price)}</span>
        <span className={`pill ${out ? "bad" : low ? "warn" : ""}`}>
          {out ? t.pos.outOfStock : <span className="num">{num(product.stock)}</span>}
        </span>
      </span>
    </button>
  );
}

export function ReceiptView({ sale }: { sale: Sale }) {
  const { t, money, num, lang, settings } = useApp();
  return (
    <div className="receipt print-area">
      <div style={{ textAlign: "center", fontWeight: 700, fontSize: 15 }}>{settings?.storeName || t.appName}</div>
      <div style={{ textAlign: "center", fontSize: 12 }}>
        {sale.ref} — {dateTime(sale.createdAt, lang)}
      </div>
      <hr />
      {sale.lines.map((l, i) => (
        <div key={i} className="row">
          <span>
            {l.name} <span className="num">× {num(l.qty, 2)}</span>
          </span>
          <span className="num">{money(l.total)}</span>
        </div>
      ))}
      <hr />
      {sale.discount > 0 && (
        <div className="row">
          <span>{t.pos.discount}</span>
          <span className="num">−{money(sale.discount)}</span>
        </div>
      )}
      <div className="row" style={{ fontWeight: 700, fontSize: 15 }}>
        <span>{t.common.total}</span>
        <span className="num">{money(sale.total)}</span>
      </div>
      {sale.paidCash > 0 && (
        <div className="row">
          <span>{t.pos.cash}</span>
          <span className="num">{money(sale.paidCash)}</span>
        </div>
      )}
      {sale.paidCard > 0 && (
        <div className="row">
          <span>{t.pos.card}</span>
          <span className="num">{money(sale.paidCard)}</span>
        </div>
      )}
      {sale.changeDue > 0 && (
        <div className="row">
          <span>{t.pos.change}</span>
          <span className="num">{money(sale.changeDue)}</span>
        </div>
      )}
    </div>
  );
}

function SalesHistory({ onClose }: { onClose(): void }) {
  const { t, money, lang, fail, toast, bumpData } = useApp();
  const { data, reload } = useLoad(() => backend.sales.list(presetRange("today"), 100), []);
  const [open, setOpen] = useState<Sale | null>(null);
  const [voiding, setVoiding] = useState<Sale | null>(null);
  const [reason, setReason] = useState("");
  const voidSale = async () => {
    if (!voiding || !reason.trim()) return;
    try {
      await backend.sales.void(voiding.id, reason);
      toast(t.pos.voided);
      setVoiding(null);
      setReason("");
      bumpData();
      reload();
    } catch (error) {
      fail(error);
    }
  };
  return (
    <Modal title={t.pos.recent} onClose={onClose} wide>
      {voiding ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void voidSale();
          }}
          style={{ display: "grid", gap: 12 }}
        >
          <div>
            {voiding.ref} — <span className="num">{money(voiding.total)}</span>
          </div>
          <label className="field">
            <span>{t.pos.voidReason}</span>
            <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} autoFocus />
          </label>
          <div style={{ display: "flex", gap: 8 }}>
            <button type="submit" className="btn primary" disabled={!reason.trim()}>
              {t.pos.void}
            </button>
            <button type="button" className="btn" onClick={() => setVoiding(null)}>
              {t.common.cancel}
            </button>
          </div>
        </form>
      ) : open ? (
        <>
          <button className="btn ghost" onClick={() => setOpen(null)} style={{ justifySelf: "start" }}>
            {t.common.close}
          </button>
          <ReceiptView sale={open} />
        </>
      ) : data?.length ? (
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th>#</th>
                <th>{t.common.date}</th>
                <th className="end">{t.common.total}</th>
                <th>{t.common.status}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {data.map((s) => (
                <tr key={s.id}>
                  <td className="num">
                    <button className="btn ghost" style={{ height: 28, padding: "0 6px" }} onClick={() => setOpen(s)}>
                      {s.ref}
                    </button>
                  </td>
                  <td>{dateTime(s.createdAt, lang)}</td>
                  <td className="end num">{money(s.total)}</td>
                  <td>{s.status === "void" ? <span className="pill bad">{t.pos.voided}</span> : <span className="pill good">✓</span>}</td>
                  <td className="end">
                    {s.status !== "void" && (
                      <button className="btn ghost danger" style={{ height: 28 }} onClick={() => setVoiding(s)}>
                        {t.pos.void}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty text={t.common.none} />
      )}
    </Modal>
  );
}

/** Shown where the store counts cash per shift: open one before selling, close it with the count. */
function ShiftControls({ shift, onChange }: { shift: Shift | null; onChange(): void }) {
  const { t, money, fail, toast, lang } = useApp();
  const [amount, setAmount] = useState("");
  const [closing, setClosing] = useState(false);
  const shifts = backend.shifts!;
  if (!shift) {
    return (
      <form
        className="ai-banner"
        style={{ margin: 12, marginBottom: 0, borderColor: "var(--warn)", background: "var(--warn-soft)" }}
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await shifts.open(toMinor(amount || 0));
            toast(t.pos.shiftOpened);
            setAmount("");
            onChange();
          } catch (error) {
            fail(error);
          }
        }}
      >
        <div style={{ flex: 1, display: "grid", gap: 6 }}>
          <b>{t.pos.shiftClosed}</b>
          <input className="input num" inputMode="decimal" placeholder={t.pos.openingFloat} value={amount} onChange={(e) => setAmount(e.target.value)} />
        </div>
        <button className="btn primary">{t.pos.openShift}</button>
      </form>
    );
  }
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 16px 0", fontSize: 12 }} className="faint">
      <span className="dot" />
      <span style={{ flex: 1 }}>{dateTime(shift.openedAt, lang)}</span>
      {closing ? (
        <form
          style={{ display: "flex", gap: 6 }}
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              const result = await shifts.close(toMinor(amount || 0));
              toast(`${t.pos.shiftClosedDone} — ${t.pos.variance}: ${money(result.variance)}`);
              setClosing(false);
              setAmount("");
              onChange();
            } catch (error) {
              fail(error);
            }
          }}
        >
          <input className="input num" style={{ width: 120, height: 30 }} inputMode="decimal" placeholder={t.pos.countedCash} value={amount} onChange={(e) => setAmount(e.target.value)} autoFocus />
          <button className="btn" style={{ height: 30 }}>{t.pos.closeShift}</button>
        </form>
      ) : (
        <button className="btn ghost" style={{ height: 28 }} onClick={() => setClosing(true)}>
          {t.pos.closeShift}
        </button>
      )}
    </div>
  );
}
