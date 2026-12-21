import type { AgentReply, Backend, ChatTurn, DateRange, Lang } from "../../shared/types";
import { localReply, parse } from "./local";

export interface AskContext {
  backend: Backend;
  lang: Lang;
  range: DateRange;
  online: boolean;
  aiConfigured: boolean;
}

/**
 * Hybrid routing: plain commands (open a screen, switch theme, add to cart) run on the device
 * instantly; questions go to Gemini when it is reachable, and fall back to the device otherwise.
 */
export async function ask(message: string, history: ChatTurn[], ctx: AskContext): Promise<AgentReply> {
  const parsed = parse(message);
  const s = parsed.scores;
  const command =
    (s.navigate >= 0.9 && parsed.page !== null && s.advice < 0.85 && s.sales < 0.9) ||
    s.appearance >= 0.9 ||
    (s.cart >= 0.9 && parsed.rest.length > 0 && s.advice < 0.85);
  if (command || !ctx.online || !ctx.aiConfigured) return localReply(message, ctx);
  try {
    return await ctx.backend.ai.chat(history, message, ctx.lang);
  } catch {
    const local = await localReply(message, ctx);
    return local;
  }
}
