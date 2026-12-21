import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { useApp, useLoad } from "../app/store";
import { backend } from "../api/backend";
import { dateTime } from "../app/dates";
import { Delta, Empty, Field, Modal, Panel, toMinor } from "../components/ui";
import { InOutBars, RankBars } from "../components/charts";

export function Money() {
  const { t, range, money, lang, fail, bumpData } = useApp();
  const { data } = useLoad(() => backend.analytics.dataset(range), [range.from, range.to]);
  const { data: expenses } = useLoad(() => backend.expenses.list(range), [range.from, range.to]);
  const [adding, setAdding] = useState(false);
  if (!data) return <div className="empty">{t.common.loading}</div>;
  const k = data.kpis;
  const p = data.prevKpis;
  const outRows = [
    { label: t.money.outPurchases, value: k.purchases },
    ...data.expenseCategories.map((e) => ({ label: e.category, value: e.amount })),
  ].filter((r) => r.value > 0);

  return (
    <div className="grid">
      <section className="ledger" style={{ gridTemplateColumns: "repeat(4, minmax(0,1fr))" }}>
        <div className="ledger-cell">
          <div className="ledger-label">{t.kpi.moneyIn}</div>
          <div className="ledger-value num" style={{ color: "var(--good)" }}>{money(k.moneyIn)}</div>
          <div className="ledger-sub">
            <Delta now={k.moneyIn} before={p.moneyIn} /> {t.money.inLabel}
          </div>
        </div>
        <div className="ledger-cell">
          <div className="ledger-label">{t.kpi.moneyOut}</div>
          <div className="ledger-value num">{money(k.moneyOut)}</div>
          <div className="ledger-sub">
            <Delta now={k.moneyOut} before={p.moneyOut} invert /> {t.money.outPurchases} + {t.money.outExpenses}
          </div>
        </div>
        <div className="ledger-cell">
          <div className="ledger-label">{t.kpi.net}</div>
          <div className="ledger-value num" style={{ color: k.net < 0 ? "var(--bad)" : undefined }}>
            {money(k.net)}
          </div>
          <div className="ledger-sub">
            <Delta now={k.net} before={p.net} />
          </div>
        </div>
        <div className="ledger-cell">
          <div className="ledger-label">{t.kpi.grossProfit}</div>
          <div className="ledger-value num">{money(k.grossProfit)}</div>
          <div className="ledger-sub">
            <Delta now={k.grossProfit} before={p.grossProfit} />
          </div>
        </div>
      </section>

      <div className="grid cols-12">
        <Panel className="span-8" title={t.dash.inOut}>
          <InOutBars data={data.daily} />
        </Panel>
        <Panel className="span-4" title={t.money.breakdown}>
          {outRows.length ? <RankBars rows={outRows} /> : <Empty text={t.common.none} />}
        </Panel>
        <Panel
          className="span-12"
          title={t.money.expenses}
          actions={
            <button className="btn primary" onClick={() => setAdding(true)}>
              <Plus size={15} />
              {t.money.addExpense}
            </button>
          }
        >
          {expenses?.length ? (
            <table className="data">
              <thead>
                <tr>
                  <th>{t.common.date}</th>
                  <th>{t.common.category}</th>
                  <th>{t.common.note}</th>
                  <th className="end">{t.common.amount}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {expenses.map((e) => (
                  <tr key={e.id}>
                    <td>{dateTime(e.createdAt, lang)}</td>
                    <td>{e.category}</td>
                    <td className="muted">{e.note}</td>
                    <td className="end num">{money(e.amount)}</td>
                    <td className="end">
                      <button
                        className="icon-btn"
                        style={{ display: "inline-grid" }}
                        aria-label={t.common.delete}
                        onClick={() => backend.expenses.remove(e.id).then(bumpData, fail)}
                      >
                        <Trash2 size={14} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <Empty text={t.common.none} />
          )}
        </Panel>
      </div>
      {adding && <ExpenseForm onClose={() => setAdding(false)} />}
    </div>
  );
}

function ExpenseForm({ onClose }: { onClose(): void }) {
  const { t, fail, toast, bumpData } = useApp();
  const [category, setCategory] = useState(t.money.categories[0]);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const save = async () => {
    try {
      await backend.expenses.create({ category, amount: toMinor(amount), note });
      toast(t.money.expenseSaved);
      bumpData();
      onClose();
    } catch (error) {
      fail(error);
    }
  };
  return (
    <Modal
      title={t.money.addExpense}
      onClose={onClose}
      footer={
        <button className="btn primary" disabled={!(toMinor(amount) > 0)} onClick={() => void save()}>
          {t.common.save}
        </button>
      }
    >
      <Field label={t.common.category}>
        <input className="input" list="expense-categories" value={category} onChange={(e) => setCategory(e.target.value)} />
        <datalist id="expense-categories">
          {t.money.categories.map((c) => (
            <option key={c} value={c} />
          ))}
        </datalist>
      </Field>
      <Field label={t.common.amount}>
        <input className="input num" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} autoFocus />
      </Field>
      <Field label={t.common.note}>
        <input className="input" value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
    </Modal>
  );
}
