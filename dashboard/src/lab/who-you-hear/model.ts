/* Who you hear, as ONE set (Lab/WhoYouHear).
 *
 * The mic's conversation is always in it - you talk to it. Picked
 * conversations join it. Everything else waits: its messages park as an
 * amber count. A hand-muted conversation is a different thing: silent even
 * in ADHD. Focus is the set of one, ADHD is everyone but the hand-muted.
 * Speech is one queue - one clip plays at a time, never two at once.
 *
 * Moving the mic: the row it moves to joins the set; the row it left stays
 * only if it was picked (otherwise it drops out, as in Focus today).
 *
 * D, the hybrid (2026-12-15): three modes, Focus | Stage | ADHD. The stage
 * is a list of its own, kept through mode changes and heard only in Stage.
 * Focus hears the mic's conversation alone, whatever is on stage. The mic
 * follows the conversation you open, so the one you open is heard because
 * the mic is there; it joins the stage only when you bring it on.
 * A, B and C never use the stage or the Stage mode: their picks are heard
 * in Focus, as before.
 */

export type Mode = "focus" | "stage" | "adhd";

export interface Clip {
  id: number;
  from: string;
}

export interface World {
  mode: Mode;
  mic: string;
  picked: string[]; // A/B/C: pick order, oldest first
  stage: string[]; // D: on stage, in the order they came on; heard in Stage only
  muted: string[]; // by hand: silent in every mode
  playing: Clip | null;
  queue: Clip[]; // heard, waiting their turn
  waiting: Record<string, number>; // parked: not heard now
  nextClipId: number;
}

export function hears(world: World, id: string): boolean {
  return heardBecause(world, id) !== null;
}

/** Why a conversation is heard: the mic is on it, it is on stage (and the
 *  Stage mode is on), both, or ADHD hears everyone. null: not heard - it
 *  waits, or it is muted by hand. */
export type HeardBecause = "mic" | "stage" | "mic+stage" | "everyone" | null;
export function heardBecause(world: World, id: string): HeardBecause {
  if (world.muted.includes(id)) return null;
  if (world.mode === "adhd") return "everyone";
  const staged = world.mode === "stage" && world.stage.includes(id);
  if (id === world.mic) return staged ? "mic+stage" : "mic";
  if (staged || world.picked.includes(id)) return "stage";
  return null;
}

/** The picked rows that are not the mic's - each takes a seat of its own. */
export const extraPicks = (world: World) => world.picked.filter((id) => id !== world.mic);

/** Re-sort every message after the set changed: heard ones queue, the rest
 *  park; a clip playing from a conversation that left the set is cut and
 *  parks. An idle player starts the next heard clip. */
export function settle(world: World): World {
  const next: World = { ...world, queue: [], waiting: { ...world.waiting } };
  const park = (id: string) => { next.waiting[id] = (next.waiting[id] ?? 0) + 1; };
  if (next.playing && !hears(next, next.playing.from)) {
    park(next.playing.from);
    next.playing = null;
  }
  for (const clip of world.queue) {
    if (hears(next, clip.from)) next.queue.push(clip);
    else park(clip.from);
  }
  for (const [id, count] of Object.entries(next.waiting)) {
    if (count > 0 && hears(next, id)) {
      for (let i = 0; i < count; i += 1) next.queue.push({ id: next.nextClipId++, from: id });
      delete next.waiting[id];
    }
  }
  if (!next.playing && next.queue.length) next.playing = next.queue.shift()!;
  return next;
}

export const setMode = (world: World, mode: Mode) => settle({ ...world, mode });

export const moveMic = (world: World, id: string) => settle({ ...world, mic: id });

/** Pick a conversation. With a seat limit (the mic takes one seat), a full
 *  house sends the longest-seated pick away; it is returned so the UI can
 *  say who stepped down. */
export function pick(world: World, id: string, seats?: number): { world: World; steppedDown: string | null } {
  if (world.muted.includes(id) || world.picked.includes(id) || id === world.mic) return { world, steppedDown: null };
  let picked = [...world.picked, id];
  let steppedDown: string | null = null;
  if (seats !== undefined && picked.filter((p) => p !== world.mic).length > seats - 1) {
    steppedDown = picked.find((p) => p !== world.mic) ?? null;
    picked = picked.filter((p) => p !== steppedDown);
  }
  return { world: settle({ ...world, picked }), steppedDown };
}

/** Put `id` on one particular seat (a drop onto an occupied seat replaces
 *  whoever sat there). */
export function seatOn(world: World, id: string, replacing: string | null, seats: number) {
  const seated = world.muted.includes(id) || world.picked.includes(id) || id === world.mic;
  if (seated) return { world, steppedDown: null };
  if (!replacing || replacing === world.mic) return pick(world, id, seats);
  const without = { ...world, picked: world.picked.filter((p) => p !== replacing) };
  return { world: pick(without, id, seats).world, steppedDown: replacing };
}

export const unpick = (world: World, id: string) => settle({ ...world, picked: world.picked.filter((p) => p !== id) });

export const clearPicks = (world: World) => settle({ ...world, picked: [] });

/** D: open a conversation. The mic follows it, so it is heard; the stage
 *  does not change. The one you left stops being heard unless it is on
 *  stage: its clip is cut and its line parks. */
export const openConversation = (world: World, id: string) => moveMic(world, id);

/** D: put a conversation on stage - the mic's one too, so it stays heard
 *  after the mic moves on. A hand-muted one stays off: it is silent in
 *  every mode. */
export function bringOnStage(world: World, id: string): World {
  if (world.muted.includes(id) || world.stage.includes(id)) return world;
  return settle({ ...world, stage: [...world.stage, id] });
}

/** D: take a conversation off the stage. While the mic is on it, it is
 *  still heard - because of the mic. */
export const leaveStage = (world: World, id: string) => settle({ ...world, stage: world.stage.filter((s) => s !== id) });

/** D: what the header's "+" offers - every conversation not on stage, in
 *  list order. */
export const offStage = (world: World, ids: string[]) => ids.filter((id) => !world.stage.includes(id));

/** D: the header's badges, at most `cap` slots. A longer stage shows
 *  `cap - 1` and counts the rest in the last slot; the mic's member is never
 *  the one hidden, so its green bar always shows. */
export function stageBadges(world: World, cap: number): { shown: string[]; more: string[] } {
  if (world.stage.length <= cap) return { shown: [...world.stage], more: [] };
  let shown = world.stage.slice(0, cap - 1);
  if (world.stage.includes(world.mic) && !shown.includes(world.mic)) shown = [...shown.slice(0, -1), world.mic];
  return { shown, more: world.stage.filter((id) => !shown.includes(id)) };
}

/** D and E: the conversation heard only because the mic is on it, while
 *  the middle mode is on - the header's dashed badge. null when the mic's
 *  conversation is in the set, hand-muted, or another mode is on. */
export const heardViaMicOnly = (world: World): string | null =>
  world.mode === "stage" && heardBecause(world, world.mic) === "mic" ? world.mic : null;

/** The clip playing now ends; the next heard one starts. */
export function nextClip(world: World): World {
  const [playing = null, ...queue] = world.queue;
  return { ...world, playing, queue };
}

/** A conversation says something: heard, it queues (and plays if the
 *  player is idle); not heard, it parks. */
export function newMessage(world: World, id: string): World {
  if (hears(world, id)) return settle({ ...world, queue: [...world.queue, { id: world.nextClipId, from: id }], nextClipId: world.nextClipId + 1 });
  return { ...world, waiting: { ...world.waiting, [id]: (world.waiting[id] ?? 0) + 1 } };
}

/** How many clips a conversation has in line (not counting the one playing). */
export const inLine = (world: World, id: string) => world.queue.filter((clip) => clip.from === id).length;
