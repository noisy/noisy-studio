/** Messages the daemon writes into a conversation on the real-time model's
 * behalf ("[REAL-TIME MODEL] ..."): a forwarded question, a request for
 * context, or a batch of the live talk. They are the real-time model's
 * actions, not your words: the log shows them as one-line event rows on its
 * side (RealtimeActionRow). `title` is the key information - the question or
 * the topic; empty for a batch of talk. */
export type RealtimeRelay = { kind: "question" | "context" | "talk"; title: string };

const PREFIX = "[REAL-TIME MODEL]";

function quoted(text: string): string {
  const start = text.indexOf("«"), end = text.indexOf("»", start + 1);
  return start >= 0 && end > start ? text.slice(start + 1, end).trim() : "";
}

export function parseRealtimeRelay(text: string): RealtimeRelay | null {
  if (!text.startsWith(PREFIX)) return null;
  if (text.includes("prosi o kontekst")) return { kind: "context", title: quoted(text) };
  if (text.includes("Zapis rozmowy na żywo")) return { kind: "talk", title: "" };
  const question = quoted(text);
  return { kind: "question", title: question || text.slice(PREFIX.length).trim().split(/(?<=[.!?])\s/)[0] };
}

/** A reasoning-model answer that a real-time session voices in its own words
 * (waiting for it, or spoken by it): the log folds it to its first sentence,
 * so the screen does not show a second, longer copy of what was said aloud. */
const REALTIME_ANSWER_STATUSES = ["queued — waiting for real-time", "played — voiced by real-time"];

export function realtimeAnswerSummary(status: string, text: string): string | undefined {
  if (!REALTIME_ANSWER_STATUSES.includes(status) || !text.trim()) return undefined;
  return text.trim().split(/(?<=[.!?…])\s/)[0];
}
