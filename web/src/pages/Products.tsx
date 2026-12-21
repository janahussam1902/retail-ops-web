import { useEffect, useMemo, useState } from "react";
import { PackagePlus, Pencil, Scale, Search } from "lucide-react";
import type { Product } from "../../shared/types";
import { useApp, useLoad } from "../app/store";
import { backend } from "../api/backend";
import { rankProducts } from "../../shared/search";
import { Empty, Field, Modal, fromMinor, toMinor } from "../components/ui";

export function Products() {
  const { t, money, num, params } = useApp();
  const [query, setQuery] = useState(params.search ?? "");
  const [category, setCategory] = useState("");
  const [showInactive, setShowInactive] = useState(false);
  const [editing, setEditing] = useState<Product | "new" | null>(null);
  const [adjusting, setAdjusting] = useState<Product | null>(null);
  const { data } = useLoad(() => backend.products.list("", { includeInactive: true }), []);
  useEffect(() => {
    setQuery(params.search ?? "");
  }, [params.search]);

  const categories = useMemo(() => [...new Set((data ?? []).map((p) => p.category).filter(Boolean))].sort(), [data]);
  const rows = useMemo(() => {
    let list = (data ?? []).filter((p) => showInactive || p.isActive);
    if (category) list = list.filter((p) => p.category === category);
    return query.trim() ? rankProducts(list, query, 500) : list;
  }, [data, query, category, showInactive]);

  return (
    <>
      <div className="toolbar">
        <div className="search">
          <Search size={16} />
          <input className="input" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t.common.search} aria-label={t.common.search} />
        </div>
        <select className="input" style={{ width: 200 }} value={category} onChange={(e) => setCategory(e.target.value)} aria-label={t.common.category}>
          <option value="">{t.common.category}: {t.common.all}</option>
          {categories.map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <label style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
          {t.products.inactive}
        </label>
        <div style={{ flex: 1 }} />
        <button className="btn primary" onClick={() => setEditing("new")}>
          <PackagePlus size={16} />
          {t.products.new}
        </button>
      </div>
      <section className="panel">
        {rows.length ? (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>{t.common.name}</th>
                  <th>{t.products.sku}</th>
                  <th>{t.common.category}</th>
                  <th className="end">{t.common.price}</th>
                  <th className="end">{t.common.cost}</th>
                  <th className="end">{t.products.margin}</th>
                  <th className="end">{t.common.stock}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {rows.map((p) => {
                  const margin = p.price ? ((p.price - p.cost) / p.price) * 100 : 0;
                  return (
                    <tr key={p.id} style={p.isActive ? undefined : { opacity: 0.55 }}>
                      <td>
                        {p.name}
                        {p.barcode && (
                          <div className="faint num" style={{ fontSize: 12 }}>
                            {p.barcode}
                          </div>
                        )}
                      </td>
                      <td className="num">{p.sku}</td>
                      <td>{p.category}</td>
                      <td className="end num">{money(p.price)}</td>
                      <td className="end num">{p.cost ? money(p.cost) : <span className="pill warn">—</span>}</td>
                      <td className="end num">{p.cost ? `${num(margin, 1)}%` : "—"}</td>
                      <td className="end">
                        <span className={`pill ${p.stock <= 0 ? "bad" : p.minStock && p.stock <= p.minStock ? "warn" : ""}`}>
                          <span className="num">{num(p.stock, 2)}</span>
                        </span>
                      </td>
                      <td className="end" style={{ whiteSpace: "nowrap" }}>
                        <button className="icon-btn" style={{ display: "inline-grid" }} onClick={() => setAdjusting(p)} aria-label={t.products.adjust} title={t.products.adjust}>
                          <Scale size={15} />
                        </button>{" "}
                        <button className="icon-btn" style={{ display: "inline-grid" }} onClick={() => setEditing(p)} aria-label={t.common.edit} title={t.common.edit}>
                          <Pencil size={15} />
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty text={data ? t.common.none : t.common.loading} />
        )}
      </section>
      {editing && <ProductForm product={editing === "new" ? null : editing} categories={categories} onClose={() => setEditing(null)} />}
      {adjusting && <AdjustForm product={adjusting} onClose={() => setAdjusting(null)} />}
    </>
  );
}

function ProductForm({ product, categories, onClose }: { product: Product | null; categories: string[]; onClose(): void }) {
  const { t, fail, toast, bumpData } = useApp();
  const [form, setForm] = useState({
    name: product?.name ?? "",
    sku: product?.sku ?? "",
    barcode: product?.barcode ?? "",
    category: product?.category ?? "",
    unit: product?.unit ?? "unit",
    price: product ? fromMinor(product.price) : "",
    cost: product ? fromMinor(product.cost) : "",
    minStock: String(product?.minStock ?? ""),
    stock: "",
  });
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [key]: e.target.value });
  const save = async () => {
    try {
      await backend.products.save({
        id: product?.id,
        name: form.name,
        sku: form.sku || `P-${Date.now().toString(36).toUpperCase()}`,
        barcode: form.barcode || null,
        category: form.category,
        unit: form.unit,
        price: toMinor(form.price),
        cost: toMinor(form.cost || 0),
        minStock: Number(form.minStock) || 0,
        stock: product ? undefined : Number(form.stock) || 0,
        isActive: product?.isActive ?? true,
      });
      toast(t.products.saved);
      bumpData();
      onClose();
    } catch (error) {
      fail(error);
    }
  };
  const toggle = async () => {
    if (!product) return;
    try {
      await backend.products.setActive(product.id, !product.isActive);
      bumpData();
      onClose();
    } catch (error) {
      fail(error);
    }
  };
  return (
    <Modal
      title={product ? product.name : t.products.new}
      onClose={onClose}
      footer={
        <>
          {product && (
            <button className="btn ghost" style={{ marginInlineEnd: "auto" }} onClick={() => void toggle()}>
              {product.isActive ? t.products.deactivate : t.products.activate}
            </button>
          )}
          <button className="btn" onClick={onClose}>
            {t.common.cancel}
          </button>
          <button className="btn primary" onClick={() => void save()} disabled={!form.name.trim() || !form.price}>
            {t.common.save}
          </button>
        </>
      }
    >
      <div className="form-grid">
        <Field label={t.common.name} full>
          <input className="input" value={form.name} onChange={set("name")} autoFocus />
        </Field>
        <Field label={t.products.sku}>
          <input className="input num" value={form.sku} onChange={set("sku")} />
        </Field>
        <Field label={t.products.barcode}>
          <input className="input num" value={form.barcode} onChange={set("barcode")} />
        </Field>
        <Field label={t.common.category}>
          <input className="input" list="categories" value={form.category} onChange={set("category")} />
          <datalist id="categories">
            {categories.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </Field>
        <Field label={t.products.unit}>
          <input className="input" value={form.unit} onChange={set("unit")} />
        </Field>
        <Field label={t.common.price}>
          <input className="input num" inputMode="decimal" value={form.price} onChange={set("price")} />
        </Field>
        <Field label={t.common.cost}>
          <input className="input num" inputMode="decimal" value={form.cost} onChange={set("cost")} />
        </Field>
        <Field label={t.products.minStock}>
          <input className="input num" inputMode="decimal" value={form.minStock} onChange={set("minStock")} />
        </Field>
        {!product && (
          <Field label={t.products.openingStock}>
            <input className="input num" inputMode="decimal" value={form.stock} onChange={set("stock")} />
          </Field>
        )}
      </div>
    </Modal>
  );
}

function AdjustForm({ product, onClose }: { product: Product; onClose(): void }) {
  const { t, num, fail, toast, bumpData } = useApp();
  const [delta, setDelta] = useState("");
  const [note, setNote] = useState("");
  const value = Number(delta.replace("−", "-"));
  const save = async () => {
    try {
      await backend.products.adjustStock(product.id, value, note);
      toast(t.products.adjusted);
      bumpData();
      onClose();
    } catch (error) {
      fail(error);
    }
  };
  return (
    <Modal
      title={`${t.products.adjust}: ${product.name}`}
      onClose={onClose}
      footer={
        <button className="btn primary" disabled={!value || !note.trim()} onClick={() => void save()}>
          {t.common.save}
        </button>
      }
    >
      <div className="muted">
        {t.common.stock}: <b className="num">{num(product.stock, 2)}</b>
        {value ? (
          <>
            {" → "}
            <b className="num">{num(product.stock + value, 2)}</b>
          </>
        ) : null}
      </div>
      <Field label={t.products.adjustBy}>
        <input className="input num" value={delta} onChange={(e) => setDelta(e.target.value)} inputMode="decimal" autoFocus />
      </Field>
      <Field label={t.common.note}>
        <input className="input" value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
    </Modal>
  );
}
