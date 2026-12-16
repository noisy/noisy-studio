/* Pinned mode (2026-12-15): who you hear is ONE set - the pinned
 * conversations and the one the mic is on. The daemon owns the rule
 * (silenced_agents, pinned_agents); this file reads its snapshot for the
 * header's badges, the list's Pinned section and the pane's line, so the
 * three cannot disagree. Pins are kept in every mode and heard only in
 * Pinned mode. A hand-muted conversation is silent in every mode.
 */
import { orderAgents } from "./components/agentOrder";
import { conversationLabel } from "./conversationLabel";
import type { DaemonStatus } from "./types";

/** In the list's projects: a running session, or an ended one the user
 *  restored. An ended session sits in Settled and speaks to nobody. */
function listed(status: DaemonStatus, name: string): boolean {
  const meta = status.agents_meta?.[name];
  return name in (status.agents ?? {}) && (meta?.online !== false || !!meta?.kept);
}

/** The pinned conversations that have a row in the projects, oldest pin
 *  first. A pin may name one that has not come back yet (after a restart),
 *  was settled or has ended: the daemon keeps it, the UI shows nothing for
 *  it - the header and the list must count the same pins. */
export function pinnedAgents(status: DaemonStatus | null): string[] {
  return status ? (status.pinned_agents ?? []).filter((name) => listed(status, name)) : [];
}

/** The conversation heard only because the mic is on it - the header's
 *  dashed badge. Pinned mode only: in Focus and ADHD it would say nothing
 *  (and cost the header its width). null when the mic's conversation is
 *  pinned, muted by hand or absent. */
export function heardViaMicOnly(status: DaemonStatus | null): string | null {
  const mic = status?.active_agent;
  if (status?.listening_mode !== "pinned" || !mic || !(mic in (status.agents ?? {}))) return null;
  if (status.pinned_agents?.includes(mic) || status.muted_agents?.includes(mic)) return null;
  return mic;
}

/** The header's badges, at most `cap` slots. A longer list shows `cap - 1`
 *  and counts the rest in the last slot; the mic's is never the hidden one,
 *  so its green bar always shows. */
export function pinBadges(pinned: string[], mic: string | null | undefined, cap: number): { shown: string[]; more: string[] } {
  if (pinned.length <= cap) return { shown: [...pinned], more: [] };
  let shown = pinned.slice(0, cap - 1);
  if (mic && pinned.includes(mic) && !shown.includes(mic)) shown = [...shown.slice(0, -1), mic];
  return { shown, more: pinned.filter((name) => !shown.includes(name)) };
}

/** What the header's "+" offers: every conversation in the projects that is
 *  not pinned, in list order. The muted ones are shown and cannot be picked. */
export function pinCandidates(status: DaemonStatus | null): string[] {
  if (!status) return [];
  const pinned = status.pinned_agents ?? [];
  return orderAgents(Object.keys(status.agents ?? {}), status.agents_meta).filter((name) => listed(status, name) && !pinned.includes(name));
}

/** How a badge, a picker row or the pane names a conversation. */
export function pinFace(status: DaemonStatus | null, name: string) {
  const label = conversationLabel(status?.agents_meta?.[name]?.label ?? status?.agent_labels?.[name], name);
  const words = label.split(/[\s/_-]+/).filter(Boolean);
  const initials = (words.length > 1 ? words.slice(0, 2).map((word) => word.charAt(0)) : [label.slice(0, 2)]).join("").toUpperCase();
  return { name, label, initials, project: status?.agents_meta?.[name]?.project ?? null };
}

/** The pins after `name` is pinned, moved or unpinned (the daemon's own rule,
 *  listener/pinned.py): in front of `before`, last for null; left out, a new
 *  pin goes last and an old one keeps its place. */
export function changedPins(pins: string[], name: string, pinned: boolean, before?: string | null): string[] {
  const others = pins.filter((kept) => kept !== name);
  if (!pinned) return others;
  if (before === undefined && pins.includes(name)) return [...pins];
  const at = before ? others.indexOf(before) : -1;
  return at === -1 ? [...others, name] : [...others.slice(0, at), name, ...others.slice(at)];
}

/** Where a row dropped on `target` lands, as the pin it goes in front of
 *  (null: last). The same feel as inside a project: a pinned row takes the
 *  target's place, so going down it lands after it; a new one lands in front. */
export function pinDropPlace(rows: string[], name: string, target: string): string | null {
  const from = rows.indexOf(name), to = rows.indexOf(target);
  if (from === -1 || from > to) return target;
  return rows[to + 1] ?? null;
}

/** The snapshot as it will read once the daemon takes a pin or unpin: the
 *  list, and in Pinned mode who is silenced (a pinned one is heard; an
 *  unpinned one waits unless the mic is on it). */
export function previewPin(status: DaemonStatus, name: string, pinned: boolean, before?: string | null): Partial<DaemonStatus> {
  const pinned_agents = changedPins(status.pinned_agents ?? [], name, pinned, before);
  if (status.listening_mode !== "pinned" || status.muted_agents?.includes(name)) return { pinned_agents };
  const silenced = (status.silenced_agents ?? []).filter((kept) => kept !== name);
  return { pinned_agents, silenced_agents: pinned || name === status.active_agent ? silenced : [...silenced, name].sort() };
}
