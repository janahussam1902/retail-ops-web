import { useRef, useState } from "react";
import { CheckCircle2, Download, FileSpreadsheet, Upload } from "lucide-react";
import type { ImportKind, ImportPreview, ImportResult } from "../../shared/types";
import { FIELDS } from "../../shared/import-fields";
import { useApp } from "../app/store";
import { backend } from "../api/backend";
import { Panel } from "../components/ui";
import { day } from "../app/dates";

export function Import() {
  const { t, num, lang, fail, toast, bumpData } = useApp();
  const sep = lang === "ar" ? "، " : ", ";
  const [kind, setKind] = useState<ImportKind>(backend.importKinds[0]);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [mapping, setMapping] = useState<Record<string, number>>({});
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const load = async (file: File) => {
    setBusy(true);
    setResult(null);
    try {
      const p = await backend.imports.preview(kind, await file.arrayBuffer(), file.name);
      setPreview(p);
      setMapping(p.mapping);
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const commit = async () => {
    if (!preview) return;
    setBusy(true);
    try {
      const r = await backend.imports.commit(preview.token, mapping);
      setResult(r);
      setPreview(null);
      bumpData();
      toast(t.import.done);
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const template = async () => {
    try {
      const file = await backend.imports.template(kind);
      const url = URL.createObjectURL(new Blob([file.data], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = file.fileName;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      fail(error);
    }
  };

  const specs = FIELDS[kind];
  const mappedFields = specs.filter((s) => (mapping[s.key] ?? -1) >= 0);

  return (
    <div className="grid" style={{ maxWidth: 1100 }}>
      <p className="muted" style={{ margin: 0 }}>
        {t.import.subtitle}
      </p>
      <div className="kind-tabs" role="group">
        {backend.importKinds.map((k) => (
          <button
            key={k}
            className="kind-tab"
            aria-pressed={kind === k}
            onClick={() => {
              setKind(k);
              setPreview(null);
              setResult(null);
            }}
          >
            <FileSpreadsheet size={16} />
            {t.import.kinds[k]}
          </button>
        ))}
        <div style={{ flex: 1 }} />
        <button className="btn ghost" onClick={() => void template()}>
          <Download size={15} />
          {t.import.template}
        </button>
      </div>

      {!preview && (
        <div
          className={`dropzone${over ? " over" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            const file = e.dataTransfer.files[0];
            if (file) void load(file);
          }}
        >
          <Upload size={28} style={{ color: "var(--ink-3)" }} />
          <div style={{ margin: "10px 0" }}>
            <button className="btn primary" onClick={() => input.current?.click()} disabled={busy}>
              {busy ? t.common.loading : t.import.choose}
            </button>
          </div>
          <div className="faint">{t.import.drop}</div>
          <input
            ref={input}
            type="file"
            accept=".xlsx,.csv"
            hidden
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void load(file);
              e.target.value = "";
            }}
          />
        </div>
      )}

      {result && (
        <div className="ai-banner" style={{ borderColor: "var(--good)", background: "var(--good-soft)" }}>
          <CheckCircle2 size={20} style={{ color: "var(--good)" }} />
          <div>
            <b>{t.import.done}</b>
            <div className="muted">
              {[`${num(result.created)} ${t.import.created}`, `${num(result.updated)} ${t.import.updated}`, `${num(result.skipped)} ${t.import.skipped}`].join(sep)}
            </div>
            {result.errors.slice(0, 5).map((e) => (
              <div key={e.row} className="faint" style={{ fontSize: 12 }}>
                #{e.row}: {e.message}
              </div>
            ))}
          </div>
        </div>
      )}

      {preview && (
        <>
          <Panel title={t.import.mapping} actions={<span className="faint">{preview.sheet}</span>}>
            <div className="map-grid">
              {specs.map((spec) => (
                <label key={spec.key} className="field">
                  <span>
                    {t.import.fields[spec.key] ?? spec.key}
                    {spec.required && <b style={{ color: "var(--bad)" }}> *</b>}
                  </span>
                  <select className="input" value={mapping[spec.key] ?? -1} onChange={(e) => setMapping({ ...mapping, [spec.key]: Number(e.target.value) })}>
                    <option value={-1}>— {t.import.notMapped} —</option>
                    {preview.headers.map((h, i) => (
                      <option key={i} value={i}>
                        {h || `#${i + 1}`}
                      </option>
                    ))}
                  </select>
                </label>
              ))}
            </div>
          </Panel>
          <Panel
            title={`${t.import.preview} — ${num(preview.totalRows)} ${t.import.rows}`}
            actions={
              <>
                {preview.errors.length > 0 && (
                  <span className="pill warn">
                    {num(preview.errors.length)} {t.import.errors}
                  </span>
                )}
                <button className="btn" onClick={() => setPreview(null)}>
                  {t.common.cancel}
                </button>
                <button className="btn primary" onClick={() => void commit()} disabled={busy}>
                  {t.import.commit}
                </button>
              </>
            }
          >
            <div className="table-wrap" style={{ maxHeight: 360 }}>
              <table className="data">
                <thead>
                  <tr>
                    {mappedFields.map((s) => (
                      <th key={s.key}>{t.import.fields[s.key] ?? s.key}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.rows.slice(0, 20).map((row, i) => (
                    <tr key={i}>
                      {mappedFields.map((s) => (
                        <td key={s.key} className={s.type !== "text" ? "num" : undefined}>
                          {formatCell(row[s.key], s.type)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {preview.errors.slice(0, 6).map((e) => (
              <div key={e.row} className="faint" style={{ fontSize: 12, marginTop: 4 }}>
                #{e.row}: {e.message}
              </div>
            ))}
          </Panel>
        </>
      )}
    </div>
  );
}

function formatCell(value: unknown, type: string): string {
  if (value === undefined || value === null) return "";
  if (type === "money") return (Number(value) / 100).toFixed(2);
  if (type === "date") return day(new Date(value as string));
  return String(value);
}
