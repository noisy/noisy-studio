import type { WaitingForUser } from "./types";

/** The words for "this agent is stuck until you act", shared by the row, its
 *  tooltip, the pane and the widget. */
const TITLES: Record<WaitingForUser["kind"], string> = {
  question: "Asks you",
  plan: "Plan to approve",
  permission: "Needs your permission",
};

export function waitTitle(wait: WaitingForUser): string {
  return wait.kind === "question" && !wait.text ? "Asks you a question" : TITLES[wait.kind];
}

/** One line: 'Asks you: Which colour? (Red / Green / Blue)'. */
export function waitLine(wait: WaitingForUser): string {
  if (!wait.text) return waitTitle(wait);
  const options = wait.options.length ? ` (${wait.options.join(" / ")})` : "";
  return `${waitTitle(wait)}: ${wait.text}${options}`;
}

/** The conversations that started to wait since the last snapshot. A wait
 *  that ended and left an older one showing is not a new one. */
export function newlyWaiting(
  before: Record<string, WaitingForUser>,
  now: Record<string, WaitingForUser>,
): string[] {
  return Object.keys(now).filter((name) => !before[name] || now[name].since > before[name].since);
}
