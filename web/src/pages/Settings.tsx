import { useEffect, useState } from "react";
import { KeyRound } from "lucide-react";
import { useApp } from "../app/store";
import { backend } from "../api/backend";
import { Field, Panel } from "../components/ui";

export function Settings() {
  const { t, lang, setLang, themeMode, setThemeMode, settings, reloadSettings, fail, toast } = useApp();
  const [storeName, setStoreName] = useState(settings?.storeName ?? "");
  const [model, setModel] = useState(settings?.aiModel ?? "");
  const [apiKey, setApiKey] = useState("");
  const [speakReplies, setSpeak] = useState(Boolean(settings?.speakReplies));
  useEffect(() => {
    setStoreName(settings?.storeName ?? "");
    setModel(settings?.aiModel ?? "");
    setSpeak(Boolean(settings?.speakReplies));
  }, [settings]);

  const save = async (patch: Parameters<typeof backend.settings.save>[0]) => {
    try {
      await backend.settings.save(patch);
      await reloadSettings();
      toast(t.settings.saved);
    } catch (error) {
      fail(error);
    }
  };

  return (
    <div className="grid" style={{ maxWidth: 720 }}>
      <Panel title={t.settings.store}>
        <div style={{ display: "flex", gap: 8 }}>
          <input className="input" value={storeName} onChange={(e) => setStoreName(e.target.value)} />
          <button className="btn primary" onClick={() => void save({ storeName })}>
            {t.common.save}
          </button>
        </div>
      </Panel>
      <Panel title={`${t.settings.language} / ${t.settings.theme}`}>
        <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
          <div className="seg" role="group" aria-label={t.settings.language}>
            <button aria-pressed={lang === "ar"} onClick={() => setLang("ar")}>
              العربية
            </button>
            <button aria-pressed={lang === "en"} onClick={() => setLang("en")}>
              English
            </button>
          </div>
          <div className="seg" role="group" aria-label={t.settings.theme}>
            {(["light", "dark", "system"] as const).map((m) => (
              <button key={m} aria-pressed={themeMode === m} onClick={() => setThemeMode(m)}>
                {t.settings[m]}
              </button>
            ))}
          </div>
        </div>
      </Panel>
      <Panel title={t.settings.ai}>
        <div style={{ display: "grid", gap: 14 }}>
          {backend.runtime === "web" ? (
            <div className="muted">
              {settings?.aiConfigured ? <span className="pill good">{t.settings.apiKeySet}</span> : null} {t.settings.serverKey}
            </div>
          ) : (
          <>
          <Field label={t.settings.apiKey}>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                className="input num"
                type="password"
                autoComplete="off"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={settings?.aiConfigured ? "••••••••••••" : "AIza…"}
              />
              <button
                className="btn primary"
                disabled={!apiKey.trim()}
                onClick={() => {
                  void save({ apiKey }).then(() => setApiKey(""));
                }}
              >
                <KeyRound size={15} />
                {t.common.save}
              </button>
            </div>
          </Field>
          <div className="faint" style={{ fontSize: 12, marginTop: -8 }}>
            {settings?.aiConfigured ? <span className="pill good">{t.settings.apiKeySet}</span> : null} {t.settings.apiKeyHint}
            {settings?.aiConfigured && (
              <button className="btn ghost danger" style={{ height: 26 }} onClick={() => void save({ apiKey: "" })}>
                {t.settings.removeKey}
              </button>
            )}
          </div>
          <Field label={t.settings.model}>
            <div style={{ display: "flex", gap: 8 }}>
              <input className="input num" value={model} onChange={(e) => setModel(e.target.value)} />
              <button className="btn" onClick={() => void save({ aiModel: model.trim() })}>
                {t.common.save}
              </button>
            </div>
          </Field>
          </>
          )}
          <label style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <input
              type="checkbox"
              checked={speakReplies}
              onChange={(e) => {
                setSpeak(e.target.checked);
                void save({ speakReplies: e.target.checked });
              }}
            />
            {t.settings.speak}
          </label>
        </div>
      </Panel>
    </div>
  );
}
