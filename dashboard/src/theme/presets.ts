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

/** Built-in themes, in picker order: the dark ones first, Classic leading,
 *  then the light ones (as BASE_IDS). Each stands on the base of its own id.
 *
 *  One speaker is a coloured card (16-18% of its accent, or paper, or solid)
 *  and the other a calm card (0-5%) that shows its colour in its name:
 *  theme.spec.ts keeps the two bubbles ΔE 8 apart. Every accent keeps 30°
 *  of OKLCH hue from every meaning colour of its base (checks.ts), which is
 *  why Classic's agent left periwinkle: 19° from the thinking violet. Names
 *  must read on their bubbles in the see-through widget too, which caps the
 *  coloured side near 18% and made Daylight's blue and plum a shade darker
 *  (they are the light swatches). Why each one looks as it does:
 *  src/lab/theme-presets/README.md. */
export const PRESETS: Preset[] = [
  {
    id: "classic", name: "Classic",
    idea: "Graphite and pastels, the first look: your words on soft teal, the agent's on a quiet card.",
    values: { base: "classic", you: side("#80d1cb", "tint", 16), agent: side("#e9a6d6", "tint", 0) },
  },
  {
    id: "velvet", name: "Velvet",
    idea: "Plum dusk: your words in dusty rose, the agent in sea-foam on a quiet card.",
    values: { base: "velvet", you: side("#f2b8d4", "tint", 18), agent: side("#9ccfd8", "tint", 5) },
  },
  {
    id: "inkwell", name: "Inkwell",
    idea: "Sumi ink and parchment: the agent speaks on wave blue, you in parchment.",
    values: { base: "inkwell", you: side("#dad6c2", "tint", 3), agent: side("#a2c0f2", "tint", 18) },
  },
  {
    id: "grove", name: "Grove",
    idea: "An evening forest: cream ink, your words in sage teal, the agent in blossom.",
    values: { base: "grove", you: side("#a0dccf", "tint", 16), agent: side("#ebb0cc", "tint", 2) },
  },
  {
    id: "fjord", name: "Fjord",
    idea: "Arctic slate: your words in frost blue, the agent in aurora mauve on deep wells.",
    values: { base: "fjord", you: side("#a3dbeb", "tint", 16), agent: side("#d9b6d3", "tint", 3) },
  },
  {
    id: "hearth", name: "Hearth",
    idea: "A warm room: your words on cream paper, the agent on dark cards under a teal name.",
    values: { base: "hearth", you: side("#f19ac4", "paper", 0), agent: side("#80d1cb", "tint", 3) },
  },
  {
    id: "tide", name: "Tide",
    idea: "Deep water: the agent speaks on aqua-lit cards, your words quiet under a pink name.",
    values: { base: "tide", you: side("#f892d6", "tint", 3), agent: side("#5ad8e8", "tint", 16) },
  },
  {
    id: "signal", name: "Signal",
    idea: "The bold one: near-black, your words on solid lime, the agent calm under a magenta name.",
    values: { base: "signal", you: side("#c6f432", "solid", 0), agent: side("#ff6ec7", "tint", 4) },
  },
  {
    id: "lift", name: "Lift",
    idea: "Classic's graphite with every colour woken up: your words on aqua, the agent's name in pink.",
    values: { base: "lift", you: side("#4fd0e6", "tint", 18), agent: side("#f58bd0", "tint", 3) },
  },
  {
    id: "porcelain", name: "Porcelain",
    idea: "Light: crisp white and steel ink, your words in blue, the agent on white cards.",
    values: { base: "porcelain", you: side("#0055ba", "tint", 16), agent: side("#a8306f", "tint", 0) },
  },
  {
    id: "vellum", name: "Vellum",
    idea: "Light: cream paper, your words in teal ink, the agent in black ink.",
    values: { base: "vellum", you: side("#075f59", "tint", 16), agent: side("#403e3c", "tint", 0) },
  },
  {
    id: "linen", name: "Linen",
    idea: "Light: rosy linen and plum ink, your words in rose, the agent in pine.",
    values: { base: "linen", you: side("#923870", "tint", 16), agent: side("#286983", "tint", 0) },
  },
  {
    id: "daylight", name: "Daylight",
    idea: "Light mode: warm paper, your words on blue, the agent on white cards under a plum name.",
    values: { base: "daylight", you: side("#1158b4", "tint", 16), agent: side("#982f81", "tint", 0) },
  },
];

export const DEFAULT_PRESET: BaseId = "classic";

export const presetById = (id: string) => PRESETS.find((p) => p.id === id);

/** Accent swatches: one colour family each, a shade per tone, so changing
 *  from a dark base to Daylight keeps "your teal" a teal that reads on
 *  paper - as a name on its own bubble up to a 16% tint, see-through over a
 *  black desktop included. Every hue sits in a free arc - aqua to blue, pink to magenta, or
 *  lime - away from the meaning colours. A base offers only the swatches
 *  that keep clear of its own meanings (lime is too close to Hearth's
 *  green, so Hearth does not offer it). */
export interface Swatch { id: string; title: string; dark: string; light?: string }

export const SWATCHES: Swatch[] = [
  { id: "teal", title: "Teal", dark: "#80d1cb", light: "#00665f" },
  { id: "aqua", title: "Aqua", dark: "#4fd0e6", light: "#00637c" },
  { id: "blue", title: "Blue", dark: "#8fb8ff", light: "#1158b4" },
  { id: "orchid", title: "Orchid", dark: "#e9a6d6", light: "#9a2c89" },
  { id: "pink", title: "Pink", dark: "#f58bd0", light: "#982f81" },
  { id: "magenta", title: "Magenta", dark: "#ff6ec7", light: "#9b0fa8" },
  { id: "lime", title: "Lime", dark: "#c6f432" },
  { id: "silver", title: "Silver", dark: "#c8cdd6", light: "#545d6b" },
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
