import type { WaitingForUser } from "../types";

/** One wait of each kind, as /status sends it, `waited` seconds old. */
export const waits = (now = Date.now() / 1000, waited = 4 * 60) => ({
  question: { kind: "question", since: now - waited, text: "Where should the retry queue live?", options: ["SQLite file", "Redis", "In memory"], more: 0 },
  plan: { kind: "plan", since: now - waited, text: "Move the retry queue out of the web process", options: [], more: 0 },
  permission: { kind: "permission", since: now - waited, text: "Bash · git push origin retry-queue", options: [], more: 0 },
}) satisfies Record<WaitingForUser["kind"], WaitingForUser>;
