import { useState, useSyncExternalStore, type ReactNode } from "react";
import { LogOut, Store } from "lucide-react";
import { useApp } from "../app/store";
import { session, type Branch } from "./session";
import { BackendError } from "./backend";

const TEXT = {
  ar: {
    title: "تسجيل الدخول",
    email: "الإيميل",
    password: "كلمة السر",
    signIn: "دخول",
    wrong: "الإيميل أو كلمة السر غلط",
    blocked: "محاولات كتير، استنى ربع ساعة وجرّب تاني",
    allBranches: "كل الفروع",
    signOut: "خروج",
  },
  en: {
    title: "Sign in",
    email: "Email",
    password: "Password",
    signIn: "Sign in",
    wrong: "The email or password is wrong",
    blocked: "Too many attempts, wait 15 minutes and try again",
    allBranches: "All branches",
    signOut: "Sign out",
  },
};

function useSession() {
  return useSyncExternalStore(session.subscribe, session.get);
}

async function signIn(email: string, password: string): Promise<void> {
  const form = new URLSearchParams({ username: email, password });
  const response = await fetch("/api/v1/auth/token", { method: "POST", body: form });
  if (!response.ok) throw new BackendError(response.status === 429 ? "blocked" : "wrong", "");
  const { access_token: token } = (await response.json()) as { access_token: string };
  const auth = { authorization: `Bearer ${token}` };
  const me = (await (await fetch("/api/v1/auth/me", { headers: auth })).json()) as { email: string; role: "admin" | "operator" | "viewer"; location_ids: number[] | null };
  const all = (await (await fetch("/api/v1/locations", { headers: auth })).json()) as (Branch & { is_active: boolean })[];
  const branches = all.filter((l) => l.is_active && (me.location_ids === null || me.location_ids.includes(l.id)));
  const remembered = session.rememberedLocation();
  const locationId = branches.some((b) => b.id === remembered) ? remembered : branches.length === 1 ? branches[0].id : null;
  session.set({ token, email: me.email, role: me.role, branches, locationId });
}

/** Asks for the password first; the token is kept in memory only. */
export function RuntimeGate({ children }: { children: ReactNode }) {
  const state = useSession();
  const { lang, reloadSettings, setLang } = useApp();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const t = TEXT[lang];
  if (state.token) return <>{children}</>;
  return (
    <div style={{ minHeight: "100%", display: "grid", placeItems: "center", padding: 24 }}>
      <form
        className="panel"
        style={{ width: "min(400px, 100%)", padding: 28, display: "grid", gap: 14 }}
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError("");
          try {
            await signIn(email.trim(), password);
            setPassword("");
            await reloadSettings();
          } catch (err) {
            setError(err instanceof BackendError && err.code === "blocked" ? t.blocked : t.wrong);
          } finally {
            setBusy(false);
          }
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div className="brand-mark">{lang === "ar" ? "ر" : "R"}</div>
          <h1 style={{ margin: 0, fontSize: 20, flex: 1 }}>{t.title}</h1>
          <button type="button" className="btn ghost" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>
            {lang === "ar" ? "EN" : "ع"}
          </button>
        </div>
        <label className="field">
          <span>{t.email}</span>
          <input className="input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        </label>
        <label className="field">
          <span>{t.password}</span>
          <input className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {error && <div style={{ color: "var(--bad)" }}>{error}</div>}
        <button className="btn primary big" disabled={busy} style={{ justifyContent: "center" }}>
          {t.signIn}
        </button>
      </form>
    </div>
  );
}

/** Branch picker and sign-out in the top bar. */
export function RuntimeControls() {
  const state = useSession();
  const { lang, bumpData } = useApp();
  const t = TEXT[lang];
  return (
    <>
      {state.branches.length > 1 && (
        <label style={{ display: "flex", alignItems: "center", gap: 6 }} title={state.email}>
          <Store size={16} className="faint" />
          <select
            className="input"
            style={{ width: "auto", height: 34 }}
            value={state.locationId ?? ""}
            onChange={(e) => {
              session.set({ locationId: e.target.value ? Number(e.target.value) : null });
              bumpData();
            }}
          >
            <option value="">{t.allBranches}</option>
            {state.branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <button className="icon-btn" onClick={() => session.signOut()} aria-label={t.signOut} title={`${t.signOut} (${state.email})`}>
        <LogOut size={16} style={{ transform: lang === "ar" ? "scaleX(-1)" : undefined }} />
      </button>
    </>
  );
}
