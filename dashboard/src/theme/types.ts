import type { BaseId } from "./bases";

/** How a speaker's bubbles are filled.
 *   tint   the accent mixed into the page's bubble colour, `strength` % of it
 *   paper  a light card with dark ink, `strength` % of the accent in it
 *   solid  the accent itself, with ink chosen to read on it */
export const BUBBLE_STYLES = ["tint", "paper", "solid"] as const;
export type BubbleStyle = (typeof BUBBLE_STYLES)[number];

/** The most accent a tinted or paper bubble takes, in %. */
export const MAX_STRENGTH = 40;

export interface SideValues {
  /** #rrggbb. Your accent also colours interface highlights. */
  accent: string;
  bubble: BubbleStyle;
  /** 0 to MAX_STRENGTH; a solid bubble ignores it. */
  strength: number;
}

/** Everything a user can change. A theme is a name for one of these. */
export interface ThemeValues {
  base: BaseId;
  you: SideValues;
  agent: SideValues;
}

export type Side = "you" | "agent";

/** A patch to the active values: one field changes, the rest stay. */
export interface ThemeEdit {
  base?: BaseId;
  you?: Partial<SideValues>;
  agent?: Partial<SideValues>;
}
