import { useCallback, useEffect, useRef, useState } from "react";
import { Mic, RotateCcw, Send, Sparkles, Square, Volume2, X } from "lucide-react";
import type { AgentBlock, ChatTurn } from "../../shared/types";
import { useApp } from "../app/store";
import { backend } from "../api/backend";
import { ask } from "../agent/assistant";
import { listen, speak, stopSpeaking, type Listening } from "../agent/voice";
import { clearAgentCache } from "../agent/local";

interface Message {
  role: "user" | "assistant";
  text: string;
  blocks?: AgentBlock[];
  source?: "local" | "gemini";
}

type VoiceState = "idle" | "listening" | "transcribing";

/** One conversation for the whole session, shared by the top bar and the drawer. */
export function useAssistant() {
  const app = useApp();
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [voice, setVoice] = useState<VoiceState>("idle");
  const [partial, setPartial] = useState("");
  const listening = useRef<Listening | null>(null);
  const appRef = useRef(app);
  appRef.current = app;
  const messagesRef = useRef(messages);
  messagesRef.current = messages;

  const send = useCallback(async (text: string) => {
    const message = text.trim();
    if (!message) return;
    const current = appRef.current;
    current.setAgentOpen(true);
    const history: ChatTurn[] = messagesRef.current.map((m) => ({ role: m.role, text: m.text }));
    setMessages((list) => [...list, { role: "user", text: message }]);
    setBusy(true);
    try {
      clearAgentCache();
      const reply = await ask(message, history, {
        backend,
        lang: current.lang,
        range: current.range,
        online: current.online,
        aiConfigured: Boolean(current.settings?.aiConfigured),
      });
      setMessages((list) => [...list, { role: "assistant", text: reply.text, blocks: reply.blocks, source: reply.source }]);
      await current.runActions(reply.actions);
      if (current.settings?.speakReplies && reply.text) speak(reply.text, current.lang);
    } catch (error) {
      current.fail(error);
    } finally {
      setBusy(false);
    }
  }, []);

  const toggleVoice = useCallback(async () => {
    if (listening.current) {
      listening.current.stop();
      listening.current = null;
      return;
    }
    const current = appRef.current;
    stopSpeaking();
    setVoice("listening");
    setPartial("");
    listening.current = await listen(current.lang, backend, current.online && Boolean(current.settings?.aiConfigured), {
      onPartial: setPartial,
      onFinal: (finalText) => {
        setPartial("");
        void send(finalText);
      },
      onTranscribing: () => setVoice("transcribing"),
      onError: (code) => {
        const t = appRef.current.t;
        appRef.current.toast(code === "no_voice" ? t.agent.voiceNeedsOnline : t.errors.internal, "error");
      },
      onEnd: () => {
        listening.current = null;
        setVoice("idle");
        setPartial("");
      },
    });
    if (!listening.current) setVoice("idle");
  }, [send]);

  return { messages, setMessages, busy, voice, partial, send, toggleVoice };
}

export type Assistant = ReturnType<typeof useAssistant>;

export function AgentBar({ assistant }: { assistant: Assistant }) {
  const { t, setAgentOpen } = useApp();
  const [value, setValue] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  const live = assistant.voice !== "idle";
  return (
    <form
      className="agent-bar"
      onSubmit={(e) => {
        e.preventDefault();
        void assistant.send(value);
        setValue("");
      }}
    >
      <button type="button" className="agent-glyph" style={{ border: 0 }} onClick={() => setAgentOpen(true)} aria-label={t.agent.title}>
        <Sparkles size={15} />
      </button>
      <input
        ref={input}
        value={live ? assistant.partial || (assistant.voice === "transcribing" ? t.agent.transcribing : t.agent.listening) : value}
        onChange={(e) => setValue(e.target.value)}
        placeholder={t.agent.placeholder}
        aria-label={t.agent.placeholder}
        readOnly={live}
      />
      {!live && <span className="kbd">{t.agent.hint}</span>}
      <button type="button" className={`mic-btn${live ? " live" : ""}`} onClick={() => void assistant.toggleVoice()} aria-label={live ? t.agent.stop : t.agent.mic}>
        {live ? <Square size={13} /> : <Mic size={16} />}
      </button>
    </form>
  );
}

export function AgentDrawer({ assistant }: { assistant: Assistant }) {
  const { t, lang, setAgentOpen, online, settings } = useApp();
  const [value, setValue] = useState("");
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [assistant.messages.length, assistant.busy]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setAgentOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setAgentOpen]);
  const live = assistant.voice !== "idle";
  const viaGemini = online && settings?.aiConfigured;

  return (
    <>
      <div className="drawer-scrim" onClick={() => setAgentOpen(false)} />
      <aside className="drawer" aria-label={t.agent.title}>
        <div className="drawer-head">
          <span className="agent-glyph">
            <Sparkles size={15} />
          </span>
          <h2>{t.agent.title}</h2>
          <span className="pill" title={viaGemini ? "Gemini" : t.common.offline}>
            <span className={`dot${viaGemini ? "" : " off"}`} /> {viaGemini ? t.agent.viaGemini : t.agent.viaLocal}
          </span>
          <button className="icon-btn" onClick={() => assistant.setMessages([])} aria-label={t.agent.clear} title={t.agent.clear}>
            <RotateCcw size={15} />
          </button>
          <button className="icon-btn" onClick={() => setAgentOpen(false)} aria-label={t.common.close}>
            <X size={16} />
          </button>
        </div>
        <div className="chat">
          {!assistant.messages.length && (
            <>
              <p className="muted" style={{ margin: 0 }}>
                {t.agent.welcome}
              </p>
              <div className="chip-row">
                {t.agent.suggestions.map((s) => (
                  <button key={s} className="chip" onClick={() => void assistant.send(s)}>
                    {s}
                  </button>
                ))}
              </div>
            </>
          )}
          {assistant.messages.map((m, i) => (
            <div key={i} className={`msg ${m.role}`}>
              {m.text}
              {m.blocks?.map((b, j) => <Block key={j} block={b} />)}
              {m.role === "assistant" && (
                <div className="msg-meta">
                  <span>{m.source === "gemini" ? t.agent.viaGemini : t.agent.viaLocal}</span>
                  <button onClick={() => speak(m.text, lang)} aria-label={t.agent.speak}>
                    <Volume2 size={13} />
                  </button>
                </div>
              )}
            </div>
          ))}
          {assistant.busy && (
            <div className="msg assistant">
              <span className="typing" aria-label={t.agent.thinking}>
                <i />
                <i />
                <i />
              </span>
            </div>
          )}
          <div ref={end} />
        </div>
        <form
          className="chat-input"
          onSubmit={(e) => {
            e.preventDefault();
            void assistant.send(value);
            setValue("");
          }}
        >
          <input
            value={live ? assistant.partial || (assistant.voice === "transcribing" ? t.agent.transcribing : t.agent.listening) : value}
            onChange={(e) => setValue(e.target.value)}
            placeholder={t.agent.placeholder}
            readOnly={live}
            autoFocus
          />
          <button type="button" className={`mic-btn${live ? " live" : ""}`} onClick={() => void assistant.toggleVoice()} aria-label={live ? t.agent.stop : t.agent.mic}>
            {live ? <Square size={13} /> : <Mic size={16} />}
          </button>
          <button type="submit" className="btn primary" disabled={assistant.busy || !value.trim()} aria-label="send">
            <Send size={15} style={{ transform: lang === "ar" ? "scaleX(-1)" : undefined }} />
          </button>
        </form>
      </aside>
    </>
  );
}

function Block({ block }: { block: AgentBlock }) {
  const { t, num } = useApp();
  const header = (key: string): string => {
    const map: Record<string, string> = {
      name: t.common.name,
      qty: t.common.qty,
      revenue: t.kpi.revenue,
      profit: t.dash.profit,
      price: t.common.price,
      stock: t.common.stock,
      days: t.inventory.cover,
      category: t.common.category,
      change: "%",
      a: "1",
      b: "2",
      baskets: t.kpi.orders,
    };
    return map[key] ?? key;
  };
  if (block.kind === "metrics" && block.metrics) {
    return (
      <div style={{ display: "flex", gap: 16, marginTop: 10, flexWrap: "wrap" }}>
        {block.metrics.map((m) => (
          <div key={m.label}>
            <div className="faint" style={{ fontSize: 12 }}>
              {m.label}
            </div>
            <div style={{ fontWeight: 600 }}>{m.value}</div>
            {m.delta !== undefined && (
              <span className={`delta ${m.delta > 0 ? "up" : m.delta < 0 ? "down" : "flat"}`}>
                <span className="num">{num(m.delta)}%</span>
              </span>
            )}
          </div>
        ))}
      </div>
    );
  }
  return (
    <table className="mini-table">
      {block.title && <caption style={{ textAlign: "start", color: "var(--ink-3)" }}>{block.title}</caption>}
      <thead>
        <tr>{block.columns?.map((c) => <th key={c}>{header(c)}</th>)}</tr>
      </thead>
      <tbody>
        {block.rows?.map((row, i) => (
          <tr key={i}>
            {row.map((cell, j) => (
              <td key={j} className={typeof cell === "number" ? "num" : undefined}>
                {typeof cell === "number" ? num(cell, 2) : cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
