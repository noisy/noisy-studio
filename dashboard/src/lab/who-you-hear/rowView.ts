import type { Conversation } from "./fixtures";

/** The five treatments on Lab/WhoYouHear:
 *  today - Focus as shipped: every row you do not hear wears the mute glyph;
 *  inverted - the heard row is marked, the rest stay plain;
 *  stage - A: picked rows move to an "On stage" section on top;
 *  lit - B: rows stay put, the lead slot picks (lit = heard);
 *  seats - C: three seats in the header, the mic takes one. */
export type Variant = "today" | "inverted" | "stage" | "lit" | "seats";

export type GlyphKind = "mutecount" | "mutespk" | "eq" | "next" | "count" | "heard" | "none";

export interface RowView {
  conv: Conversation;
  glyph: { kind: GlyphKind; n?: number; title: string };
  mic: boolean;
  viewing: boolean;
  quiet: boolean; // not heard now: a quieter title, nothing red
  waited: string; // meta column, beside parked messages
  leadToggle: { on: boolean; title: string } | null; // B: the lead slot picks
  actions: { id: string; label: string; title: string }[];
  badge: boolean; // outside its project: name it
  draggable: boolean;
  talkHere?: boolean; // false in D, where opening a row moves the mic
}
