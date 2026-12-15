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
 */

export type Mode = "focus" | "adhd";

export interface Clip {
  id: number;
  from: string;
}

export interface World {
  mode: Mode;
  mic: string;
  picked: string[]; // pick order, oldest first
  muted: string[]; // by hand: silent in every mode
  playing: Clip | null;
  queue: Clip[]; // heard, waiting their turn
  waiting: Record<string, number>; // parked: not heard now
  nextClipId: number;
}

export function hears(world: World, id: string): boolean {
  if (world.muted.includes(id)) return false;
  return world.mode === "adhd" || id === world.mic || world.picked.includes(id);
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
