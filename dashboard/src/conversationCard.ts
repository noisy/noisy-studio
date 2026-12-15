/** Shared lifecycle presentation; surfaces choose placement, not meaning. */
import { bubbleIdentity, speakerStyle } from "./components/bubbleIdentity";
import type { DaemonStatus, Utterance } from "./types";
import { statusToState, timelineZone, type TimelineZone } from "./machines/chat";
import { statusChip } from "./components/bubbleStatus";

export type Speakers = Pick<DaemonStatus, "speaker_colors" | "speaker_labels">;

export function replyText(u: Utterance) {
  return u.text.trim() ? u.text : "rendering voice response…";
}

export function conversationCard(u: Utterance, zone?: TimelineZone, speakers?: Speakers | null) {
  const role: "user" | "claude" = u.role === "user" ? "user" : "claude";
  const state = statusToState(role, u);
  const inFlight = role === "user" && (state === "recording" || state === "transcribing");
  const chip = statusChip(u, role);
  const placeholder = state === "recording" ? "Listening…"
    : state === "transcribing" ? "Transcribing your message…" : u.status;
  return {
    id: u.id, role, zone: zone ?? timelineZone(role, u), inFlight,
    text: role === "claude" ? replyText(u) : u.text.trim() ? u.text : placeholder,
    identity: role === "claude"
      ? bubbleIdentity(u, speakerStyle(u, speakers?.speaker_colors, speakers?.speaker_labels))
      : undefined,
    statusKind: chip.kind, statusLabel: chip.label,
  };
}

/** Limit history without hiding work that still needs attention. */
export function limitSettledHistory(cards: ReturnType<typeof conversationCard>[], limit: number) {
  const settled = cards.filter(card => card.zone === "done" && !card.inFlight);
  const recent = new Set(settled.slice(Math.max(0, settled.length - limit)));
  return cards.filter(card => card.inFlight || card.zone !== "done" || recent.has(card));
}
