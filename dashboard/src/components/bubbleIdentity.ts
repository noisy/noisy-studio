import type { Utterance } from "../types";
import { realtimeAnswerSummary } from "./realtimeRelay";

type SpeakerStyle = { tint: "normal" | "green" | "purple" | "red"; label: string };

export function speakerStyle(u: Utterance, colors?: Record<string, string>, labels?: Record<string, string>): SpeakerStyle {
  const key = u.speaker ?? "";
  const tint = colors?.[key];
  return {
    tint: tint === "normal" || tint === "purple" || tint === "red" ? tint : "green",
    label: labels?.[key] ?? "",
  };
}

/** A guest shares the conversation, never the main agent's byline. */
export function bubbleIdentity(u: Utterance, { tint, label }: SpeakerStyle) {
  const daemon = u.role === "daemon";
  const speaker = u.speaker?.trim();
  const agent = u.agent_label?.trim() || "Agent";
  const name = daemon ? "Noisy Studio" : speaker ? label || `${speaker} · ${agent}` : agent;
  const viaRealtime = realtimeAnswerSummary(u.status, u.text);
  return {
    who: name.toUpperCase() + (viaRealtime ? " · VIA REAL-TIME" : ""),
    accent: daemon ? "cyan" : "violet",
    variant: speaker && !daemon && tint !== "normal" ? "guest" : "agent",
    tint: tint === "normal" ? "green" : tint,
  } as const;
}

export type BubbleIdentity = ReturnType<typeof bubbleIdentity>;
