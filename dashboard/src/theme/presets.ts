/** The built-in themes, the accent swatches offered for editing, and the
 *  accent names of the picker themes replaced (for migration). */
import { BASES, MEANINGS, type BaseId, type Tone } from "./bases";
import { hueGap, NEUTRAL_CHROMA, toOklch } from "./colour";
import type { ThemeValues } from "./types";

export interface Preset {
  id: BaseId;
  name: string;
  /** One line for the picker. */
  idea: string;
  values: ThemeValues;
}

const side = (accent: string, bubble: ThemeValues["you"]["bubble"], strength: number) => ({ accent, bubble, strength });

/** Built-in themes, in picker order. Each stands on the base of its own id.
 *  Every accent keeps 30° of OKLCH hue from every meaning colour of its base
 *  (checks.ts), which is why Classic's agent left periwinkle: 19° from the
 *  thinking violet. */
export const PRESETS: Preset[] = [
  {
    id: "classic", name: "Classic",
    idea: "Graphite and pastels: the look before themes.",
    values: { base: "classic", you: side("#80d1cb", "tint", 8), agent: side("#e9a6d6", "tint", 5) },
  },
  {
    id: "lift", name: "Lift",
    idea: "The same graphite, colours woken up: aqua you, pink agent.",
    values: { base: "lift", you: side("#4fd0e6", "tint", 18), agent: side("#f58bd0", "tint", 14) },
  },
  {
    id: "hearth", name: "Hearth",
    idea: "A warm room: your words on paper, the agent on dark cards.",
    values: { base: "hearth", you: side("#f19ac4", "paper", 0), agent: side("#6fd3e0", "tint", 7) },
  },
  {
    id: "tide", name: "Tide",
    idea: "Deep water instead of grey: pink you, aqua agent.",
    values: { base: "tide", you: side("#f892d6", "tint", 16), agent: side("#5ad8e8", "tint", 13) },
  },
  {
    id: "signal", name: "Signal",
    idea: "The bold one: near-black, solid lime bubbles, magenta agent.",
    values: { base: "signal", you: side("#c6f432", "solid", 0), agent: side("#ff6ec7", "tint", 24) },
  },
  {
    id: "daylight", name: "Daylight",
    idea: "Light mode: warm paper, white panels, blue you, plum agent.",
    values: { base: "daylight", you: side("#1d63c4", "tint", 11), agent: side("#a3398a", "tint", 0) },
  },
];

export const DEFAULT_PRESET: BaseId = "classic";

export const presetById = (id: string) => PRESETS.find((p) => p.id === id);

/** Accent swatches: one colour family each, a shade per tone, so changing
 *  from a dark base to Daylight keeps "your teal" a teal that reads on
 *  paper. Every hue sits in a free arc - aqua to blue, pink to magenta, or
 *  lime - away from the meaning colours. A base offers only the swatches
 *  that keep clear of its own meanings (lime is too close to Hearth's
 *  green, so Hearth does not offer it). */
export interface Swatch { id: string; title: string; dark: string; light?: string }

export const SWATCHES: Swatch[] = [
  { id: "teal", title: "Teal", dark: "#80d1cb", light: "#0f766e" },
  { id: "aqua", title: "Aqua", dark: "#4fd0e6", light: "#0e7490" },
  { id: "blue", title: "Blue", dark: "#8fb8ff", light: "#1d63c4" },
  { id: "orchid", title: "Orchid", dark: "#e9a6d6", light: "#9d2f8c" },
  { id: "pink", title: "Pink", dark: "#f58bd0", light: "#a3398a" },
  { id: "magenta", title: "Magenta", dark: "#ff6ec7", light: "#a21caf" },
  { id: "lime", title: "Lime", dark: "#c6f432" },
  { id: "silver", title: "Silver", dark: "#c8cdd6", light: "#5b6472" },
];

const HUE_GAP = 30;

export function swatchesFor(baseId: BaseId): { id: string; title: string; hex: string }[] {
  const base = BASES[baseId];
  const clear = (hex: string) => toOklch(hex).c < NEUTRAL_CHROMA || MEANINGS.every((m) => hueGap(hex, base[m]) >= HUE_GAP);
  return SWATCHES.flatMap((s) => {
    const hex = base.tone === "light" ? s.light : s.dark;
    return hex && clear(hex) ? [{ id: s.id, title: s.title, hex }] : [];
  });
}

/** The same family's shade for the other tone, when the accent is a swatch.
 *  Any other colour keeps its hue and moves in lightness (store.ts). */
export function counterpart(hex: string, tone: Tone): string | undefined {
  const h = hex.toLowerCase();
  const family = SWATCHES.find((s) => s.dark === h || s.light === h);
  return family ? (tone === "light" ? family.light : family.dark) : undefined;
}

/** The ten named accents of the picker themes replaced (tokens.css
 *  [data-accent], until 2026-12-11), for migrating a saved choice. */
export const LEGACY_ACCENTS: Record<string, string> = {
  amber: "#e2bd88", blue: "#9cbfff", teal: "#80d1cb", mint: "#b0dba0", lavender: "#c8b5f4",
  rose: "#ecaabd", peach: "#f0bd9e", coral: "#efaaa0", periwinkle: "#adb6f5", silver: "#c8cdd6",
};
