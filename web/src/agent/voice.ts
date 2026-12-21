import type { Backend, Lang } from "../../shared/types";

interface RecognitionLike {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((event: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}

type RecognitionCtor = new () => RecognitionLike;

function nativeRecognition(runtime: Backend["runtime"]): RecognitionCtor | null {
  // Chromium inside Electron exposes the API but has no speech service behind it
  if (runtime === "desktop") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export interface Listening {
  stop(): void;
}

export interface VoiceEvents {
  onPartial(text: string): void;
  onFinal(text: string): void;
  onTranscribing(): void;
  onError(code: "no_voice" | "denied" | "failed"): void;
  onEnd(): void;
}

/** Browser speech recognition where it works, otherwise record and let Gemini transcribe. */
export async function listen(lang: Lang, backend: Backend, canTranscribe: boolean, events: VoiceEvents): Promise<Listening | null> {
  const Native = nativeRecognition(backend.runtime);
  if (Native) {
    const recognition = new Native();
    recognition.lang = lang === "ar" ? "ar-EG" : "en-US";
    recognition.interimResults = true;
    recognition.continuous = false;
    let finalText = "";
    recognition.onresult = (event) => {
      let partial = "";
      for (let i = 0; i < event.results.length; i++) {
        const result = event.results[i];
        if (result.isFinal) finalText += result[0].transcript;
        else partial += result[0].transcript;
      }
      events.onPartial(finalText + partial);
    };
    recognition.onerror = (event) => events.onError(event.error === "not-allowed" ? "denied" : "failed");
    recognition.onend = () => {
      if (finalText.trim()) events.onFinal(finalText.trim());
      events.onEnd();
    };
    recognition.start();
    return { stop: () => recognition.stop() };
  }

  if (!canTranscribe || !navigator.mediaDevices?.getUserMedia) {
    events.onError("no_voice");
    return null;
  }
  let stream: MediaStream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch {
    events.onError("denied");
    return null;
  }
  const mime = MediaRecorder.isTypeSupported("audio/webm;codecs=opus") ? "audio/webm;codecs=opus" : "audio/webm";
  const recorder = new MediaRecorder(stream, { mimeType: mime });
  const chunks: Blob[] = [];
  recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  recorder.onstop = async () => {
    stream.getTracks().forEach((track) => track.stop());
    if (!chunks.length) return events.onEnd();
    events.onTranscribing();
    try {
      const audio = await new Blob(chunks, { type: "audio/webm" }).arrayBuffer();
      const text = await backend.ai.transcribe(audio, "audio/webm", lang);
      if (text.trim()) events.onFinal(text.trim());
    } catch {
      events.onError("failed");
    }
    events.onEnd();
  };
  recorder.start();
  // a spoken request rarely needs more than 20 seconds
  const limit = setTimeout(() => recorder.state === "recording" && recorder.stop(), 20_000);
  return {
    stop: () => {
      clearTimeout(limit);
      if (recorder.state === "recording") recorder.stop();
    },
  };
}

export function speak(text: string, lang: Lang): void {
  if (!("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text.replace(/[-•*#]/g, " "));
  utterance.lang = lang === "ar" ? "ar-EG" : "en-US";
  const voices = window.speechSynthesis.getVoices();
  const voice =
    voices.find((v) => v.lang.toLowerCase() === utterance.lang.toLowerCase()) ??
    voices.find((v) => v.lang.toLowerCase().startsWith(lang));
  if (voice) utterance.voice = voice;
  utterance.rate = lang === "ar" ? 0.95 : 1;
  window.speechSynthesis.speak(utterance);
}

export function stopSpeaking(): void {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
}
