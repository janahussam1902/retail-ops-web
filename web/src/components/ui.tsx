import { useEffect, type ReactNode } from "react";
import { ArrowDownRight, ArrowUpRight, Minus, X } from "lucide-react";
import { useApp } from "../app/store";

export function Modal({
  title,
  onClose,
  children,
  footer,
  wide,
}: {
  title: string;
  onClose(): void;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  const { t } = useApp();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-scrim" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal${wide ? " wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label={t.common.close}>
            <X size={16} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Toasts() {
  const { toasts } = useApp();
  return (
    <div className="toast-host" role="status" aria-live="polite">
      {toasts.map((toast) => (
        <div key={toast.id} className={`toast ${toast.kind === "error" ? "error" : ""}`}>
          {toast.text}
        </div>
      ))}
    </div>
  );
}

export function Delta({ now, before, invert = false }: { now: number; before: number; invert?: boolean }) {
  const { num } = useApp();
  if (!before) return <span className="delta flat">—</span>;
  const change = ((now - before) / Math.abs(before)) * 100;
  const rounded = Math.round(change);
  const good = invert ? rounded < 0 : rounded > 0;
  const cls = rounded === 0 ? "flat" : good ? "up" : "down";
  const Icon = rounded === 0 ? Minus : rounded > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={`delta ${cls}`}>
      <Icon size={13} aria-hidden />
      <span className="num">{num(Math.abs(rounded))}%</span>
    </span>
  );
}

export function Empty({ icon, text, action }: { icon?: ReactNode; text: string; action?: ReactNode }) {
  return (
    <div className="empty">
      {icon}
      <div>{text}</div>
      {action && <div style={{ marginTop: 14 }}>{action}</div>}
    </div>
  );
}

export function Field({ label, children, full }: { label: string; children: ReactNode; full?: boolean }) {
  return (
    <label className={`field${full ? " full" : ""}`}>
      <span>{label}</span>
      {children}
    </label>
  );
}

export function Panel({ title, actions, children, className = "" }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`panel ${className}`}>
      {(title || actions) && (
        <div className="panel-head">
          <h3>{title}</h3>
          {actions}
        </div>
      )}
      <div className="panel-body">{children}</div>
    </section>
  );
}

/** Pounds typed by a person -> piastres. */
export function toMinor(value: string | number): number {
  const n = typeof value === "number" ? value : Number(String(value).replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x0660)).replace(/,/g, ""));
  return Number.isFinite(n) ? Math.round(n * 100) : 0;
}

export function fromMinor(minor: number): string {
  return String(Math.round(minor) / 100);
}

export function uid(): string {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}
