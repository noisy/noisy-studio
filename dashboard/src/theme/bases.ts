/** The backgrounds a theme can stand on: neutrals, chrome and the meaning
 *  colours, one set per built-in theme (from Lab/ColorSchemes, 2026-12-11).
 *
 *  A base is NOT customisable token by token. It fixes the meaning colours
 *  (waiting amber, mute red, speaking green, thinking violet, warning) for
 *  everything that stands on it: an accent never recolours a meaning. They
 *  differ between bases only so that they read - Daylight darkens them
 *  until they work as text on paper. */

export const BASE_IDS = ["classic", "lift", "hearth", "tide", "signal", "daylight"] as const;
export type BaseId = (typeof BASE_IDS)[number];
export type Tone = "dark" | "light";

export interface Base {
  id: BaseId;
  /** What the user picks it by: the background, not the preset's name. */
  label: string;
  tone: Tone;
  bg0: string; bg1: string; panel: string; surfaceHover: string;
  line: string; lineStrong: string;
  ink: string; muted: string;
  /** Chrome: structure, resting text, a picked mode. */
  cyan: string; cyanHi: string; cyanDim: string;
  waiting: string; waitingDim: string;
  red: string; green: string; warning: string;
  violet: string; violetHi: string; violetDim: string;
  /** A "paper" bubble's fill: a light card, whatever the page. */
  paper: string;
  /** What a tinted bubble's accent is mixed into. */
  bubble: string;
  /** The least share of the accent in a tinted bubble's border, in %. */
  edge: number;
  /** Literal overrides of derived tokens, where today's look must not move. */
  selected?: string;
  selection?: string;
}

export const BASES: Record<BaseId, Base> = {
  /* Today's graphite, the look before themes (main, 11 Dec 2026). */
  classic: {
    id: "classic", label: "Graphite", tone: "dark",
    bg0: "#151619", bg1: "#1b1d21", panel: "#202226", surfaceHover: "#2c2f35",
    line: "#363940", lineStrong: "#565c67", ink: "#edeef0", muted: "#a3a8b2",
    cyan: "#9ebcf5", cyanHi: "#d7e4fc", cyanDim: "#8eabdb",
    waiting: "#e2bd88", waitingDim: "#a98a62", red: "#f0a1a1", green: "#9bceb1", warning: "#f2cf66",
    violet: "#c3b7e6", violetHi: "#e0d9f3", violetDim: "#a99bc9",
    paper: "#eceef2", bubble: "#1b1d21", edge: 18,
    selected: "#2d394d", selection: "#455b7f",
  },
  /* The same graphite; every colour more saturated. */
  lift: {
    id: "lift", label: "Bright graphite", tone: "dark",
    bg0: "#141519", bg1: "#1a1c21", panel: "#1f2127", surfaceHover: "#2b2e36",
    line: "#343843", lineStrong: "#565c6a", ink: "#f0f1f4", muted: "#a9aebb",
    cyan: "#93bcff", cyanHi: "#d6e5ff", cyanDim: "#7a9fd8",
    waiting: "#f5b748", waitingDim: "#b8883a", red: "#ff7f86", green: "#6fdc98", warning: "#f5d36b",
    violet: "#b9a1ff", violetHi: "#ddd2ff", violetDim: "#9a85d6",
    paper: "#eceef3", bubble: "#1a1c21", edge: 18,
  },
  /* Warm charcoal and cream ink. */
  hearth: {
    id: "hearth", label: "Warm charcoal", tone: "dark",
    bg0: "#1b1714", bg1: "#221d19", panel: "#28221e", surfaceHover: "#362e28",
    line: "#40372f", lineStrong: "#64584d", ink: "#f6efe6", muted: "#b9ad9f",
    cyan: "#a9c0f0", cyanHi: "#dce6fb", cyanDim: "#8ea6d6",
    waiting: "#f4b54a", waitingDim: "#b5873a", red: "#ff8274", green: "#86d69c", warning: "#f2cf66",
    violet: "#bba5ff", violetHi: "#ded3ff", violetDim: "#9b88d6",
    paper: "#f2e8d9", bubble: "#28221e", edge: 40,
  },
  /* Deep blue-teal neutrals with ice chrome. */
  tide: {
    id: "tide", label: "Deep water", tone: "dark",
    bg0: "#0c1820", bg1: "#102029", panel: "#142631", surfaceHover: "#1d3441",
    line: "#24404f", lineStrong: "#3d6275", ink: "#eaf5f9", muted: "#9db8c5",
    cyan: "#8fcff2", cyanHi: "#d5effd", cyanDim: "#74afd0",
    waiting: "#ffbe55", waitingDim: "#bf8d3f", red: "#ff7d7d", green: "#6ee0a0", warning: "#ffd866",
    violet: "#b8a4ff", violetHi: "#ddd4ff", violetDim: "#9886d6",
    paper: "#e4eff3", bubble: "#102029", edge: 18,
  },
  /* Near-black and full chroma. */
  signal: {
    id: "signal", label: "Near-black", tone: "dark",
    bg0: "#0b0c10", bg1: "#12141a", panel: "#161921", surfaceHover: "#222633",
    line: "#2a2f3d", lineStrong: "#474e63", ink: "#f7f8fc", muted: "#a8aec2",
    cyan: "#7fb0ff", cyanHi: "#cfe0ff", cyanDim: "#6a94d6",
    waiting: "#ffb31f", waitingDim: "#c0861a", red: "#ff5263", green: "#3fe08a", warning: "#ffd23f",
    violet: "#a98bff", violetHi: "#d6c9ff", violetDim: "#8a70d6",
    paper: "#eef0f5", bubble: "#12141a", edge: 18,
  },
  /* Light mode: warm paper, white panels, dark ink, slate chrome. */
  daylight: {
    id: "daylight", label: "Paper (light)", tone: "light",
    bg0: "#f3f0e9", bg1: "#fbfaf6", panel: "#ffffff", surfaceHover: "#e9e4d9",
    line: "#ddd6c9", lineStrong: "#b5ab9b", ink: "#1f1d1a", muted: "#5a534b",
    cyan: "#3f5068", cyanHi: "#1f2a3a", cyanDim: "#56657a",
    waiting: "#8f5000", waitingDim: "#c79a5a", red: "#b8262c", green: "#17693a", warning: "#7a5a00",
    violet: "#6a3fc0", violetHi: "#4a2896", violetDim: "#8d72d4",
    paper: "#ffffff", bubble: "#ffffff", edge: 30,
  },
};

/** The meaning colours by name, as `checks.ts` keeps accents away from them. */
export const MEANINGS = ["waiting", "red", "green", "violet", "warning"] as const;
export type Meaning = (typeof MEANINGS)[number];
export const MEANING_LABELS: Record<Meaning, string> = {
  waiting: "the waiting amber",
  red: "the mute red",
  green: "the speaking green",
  violet: "the thinking violet",
  warning: "the warning yellow",
};
