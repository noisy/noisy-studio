/** A long voice message handed out in parts (#38): how its cards read.

While the user is still talking, each part is its own card, the earlier
ones marked "continues…". Once the message is finished - its final part,
even a scratched one, is out of recording and transcription - its parts
stack under ONE header at the last part's place, where the whole message
entered the conversation.
A message in one part has no part fields and is untouched here. */
import { statusToState } from "./machines/chat";
import type { Utterance } from "./types";

/** The tag a single part's card wears: "Part 1 · continues…", "Part 2". */
export function partLabel(u: Pick<Utterance, "part" | "final">): string {
  if (!u.part) return "";
  return u.final === false ? `Part ${u.part} · continues…` : `Part ${u.part}`;
}

export interface PartStacks {
  /** The card a finished message renders at -> all its shown parts, in order. */
  stacks: Map<number, Utterance[]>;
  /** Cards folded into a stack at another card's place: not rendered alone. */
  folded: Set<number>;
}

/**
 * Group the shown cards of every finished message.
 * @param all every card, the hidden ones too: a scratched last part is not
 *   shown, but it still says the message is over.
 * @param shown the cards the feed renders outside the composer.
 */
export function partStacks(all: Utterance[], shown: Utterance[]): PartStacks {
  const settled = (u: Utterance) => !["recording", "transcribing"].includes(statusToState("user", u) ?? "");
  const finished = new Set(all.filter((u) => u.part && u.final === true && settled(u)).map((u) => u.message_id));
  const groups = new Map<number, Utterance[]>();
  for (const u of shown) {
    if (u.role !== "user" || !u.part || u.message_id === undefined || !finished.has(u.message_id)) continue;
    groups.set(u.message_id, [...(groups.get(u.message_id) ?? []), u]);
  }
  const stacks = new Map<number, Utterance[]>();
  const folded = new Set<number>();
  for (const parts of groups.values()) {
    parts.sort((a, b) => (a.part ?? 0) - (b.part ?? 0));
    const last = parts[parts.length - 1];
    stacks.set(last.id, parts);
    parts.slice(0, -1).forEach((u) => folded.add(u.id));
  }
  return { stacks, folded };
}
