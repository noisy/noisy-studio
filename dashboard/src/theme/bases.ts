/** The backgrounds a theme can stand on: neutrals, chrome and the meaning
 *  colours, one set per built-in theme (from Lab/ColorSchemes, 2026-12-11).
 *
 *  A base is NOT customisable token by token. It fixes the meaning colours
 *  (waiting amber, mute red, speaking green, thinking violet, warning) for
 *  everything that stands on it: an accent never recolours a meaning. They
 *  differ between bases only so that they read - Daylight darkens them
 *  until they work as text on paper. */

export const BASE_IDS = [
  // Dark ones first, then light: the theme picker, the Background row and
  // the stories all list them in this order. In each group the most refined
  // lead (Classic first); Lift and Daylight, near-duplicates of Classic and
  // Porcelain, close their groups (PRESETS.md beside this file).
  "classic", "velvet", "inkwell", "grove", "fjord", "hearth", "tide", "signal", "lift",
  "porcelain", "vellum", "linen", "daylight",
] as const;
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
  /* Plum dusk, after Rosé Pine: lavender ink, gold waiting, iris thinking. */
  velvet: {
    id: "velvet", label: "Plum night", tone: "dark",
    bg0: "#191724", bg1: "#1d1b2b", panel: "#1f1d2e", surfaceHover: "#2c2942",
    line: "#312e47", lineStrong: "#524f67", ink: "#e0def4", muted: "#a9a5c4",
    cyan: "#9fc3e6", cyanHi: "#d6e6f7", cyanDim: "#86a8c9",
    waiting: "#f6c177", waitingDim: "#b38d5a", red: "#ef8b84", green: "#9ed6b0", warning: "#f3d68a",
    violet: "#c4a7e7", violetHi: "#e2d6f5", violetDim: "#a28dc4",
    paper: "#faf4ed", bubble: "#1c192c", edge: 18,
  },
  /* Sumi ink, after Kanagawa: blue-black paper-dark, parchment ink. */
  inkwell: {
    id: "inkwell", label: "Ink", tone: "dark",
    bg0: "#16161d", bg1: "#1a1a22", panel: "#1f1f28", surfaceHover: "#2a2a37",
    line: "#2c2c39", lineStrong: "#54546d", ink: "#dcd7ba", muted: "#aaa79a",
    cyan: "#9cabca", cyanHi: "#d4dcec", cyanDim: "#8290ae",
    waiting: "#e6ad6a", waitingDim: "#a6805a", red: "#f0766d", green: "#98bb6c", warning: "#e6c384",
    violet: "#a99bd6", violetHi: "#d6cff0", violetDim: "#8c80b5",
    paper: "#f2ecd2", bubble: "#1c1c25", edge: 18,
  },
  /* Evening forest, after Everforest: green-grey layers and cream ink. */
  grove: {
    id: "grove", label: "Forest", tone: "dark",
    bg0: "#212825", bg1: "#252c29", panel: "#2a322f", surfaceHover: "#35403b",
    line: "#38433e", lineStrong: "#56635b", ink: "#ddd3ba", muted: "#b0b9ae",
    cyan: "#9fc2cf", cyanHi: "#d6e8ee", cyanDim: "#82a5b2",
    waiting: "#e2ad69", waitingDim: "#a5825a", red: "#f09486", green: "#a7c080", warning: "#e3c573",
    violet: "#bcace4", violetHi: "#dcd3f2", violetDim: "#998bbd",
    paper: "#fdf6e3", bubble: "#1c2220", edge: 18,
  },
  /* Arctic slate, after Nord: polar-night layers, snow ink, aurora meanings. */
  fjord: {
    id: "fjord", label: "Slate", tone: "dark",
    bg0: "#242933", bg1: "#2a2f3a", panel: "#2e3440", surfaceHover: "#373d4b",
    line: "#3b4252", lineStrong: "#4c566a", ink: "#eceff4", muted: "#b4bccb",
    cyan: "#9dbbd9", cyanHi: "#d8e5f2", cyanDim: "#819fbd",
    waiting: "#e9b67c", waitingDim: "#a8845e", red: "#ee9a96", green: "#a3be8c", warning: "#ebcb8b",
    violet: "#b9acea", violetHi: "#ddd6f6", violetDim: "#9a8ec6",
    paper: "#eceff4", bubble: "#1d2129", edge: 18,
  },
  /* Warm charcoal and cream ink. Paper a shade below white, so your cards
     do not glare; tinted bubbles sink a step below the panel. */
  hearth: {
    id: "hearth", label: "Warm charcoal", tone: "dark",
    bg0: "#1b1714", bg1: "#221d19", panel: "#28221e", surfaceHover: "#362e28",
    line: "#40372f", lineStrong: "#64584d", ink: "#f6efe6", muted: "#b9ad9f",
    cyan: "#a9c0f0", cyanHi: "#dce6fb", cyanDim: "#8ea6d6",
    waiting: "#f4b54a", waitingDim: "#b5873a", red: "#ff8274", green: "#86d69c", warning: "#f2cf66",
    violet: "#bba5ff", violetHi: "#ded3ff", violetDim: "#9b88d6",
    paper: "#ebe1cf", bubble: "#221d19", edge: 22,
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
  /* Light: cool white and steel ink, after GitHub's Primer. */
  porcelain: {
    id: "porcelain", label: "White (light)", tone: "light",
    bg0: "#eef1f4", bg1: "#f4f6f8", panel: "#f7f8fa", surfaceHover: "#e3e8ed",
    line: "#d8dee4", lineStrong: "#b4bec8", ink: "#1f2328", muted: "#59636e",
    cyan: "#3d4f63", cyanHi: "#1f2a37", cyanDim: "#56677a",
    waiting: "#875a00", waitingDim: "#c9a25a", red: "#c11f2b", green: "#16743a", warning: "#735600",
    violet: "#7444cc", violetHi: "#5e37b0", violetDim: "#a88be6",
    paper: "#ffffff", bubble: "#ffffff", edge: 18,
  },
  /* Light: cream paper and black ink, after Flexoki. */
  vellum: {
    id: "vellum", label: "Parchment (light)", tone: "light",
    bg0: "#f2f0e5", bg1: "#f7f5eb", panel: "#faf8ef", surfaceHover: "#e6e4d9",
    line: "#dad8ce", lineStrong: "#b7b5ac", ink: "#100f0f", muted: "#5c5b56",
    cyan: "#3d4d5c", cyanHi: "#1c2731", cyanDim: "#575653",
    waiting: "#8a5009", waitingDim: "#d0a15a", red: "#af3029", green: "#536a08", warning: "#715a00",
    violet: "#5e409d", violetHi: "#45307a", violetDim: "#8b7ec8",
    paper: "#ffffff", bubble: "#fffdf7", edge: 18,
  },
  /* Light: rosy linen and plum-grey ink, after Rosé Pine Dawn. */
  linen: {
    id: "linen", label: "Rose cream (light)", tone: "light",
    bg0: "#f4ede8", bg1: "#f8f2ec", panel: "#faf4ed", surfaceHover: "#ece2da",
    line: "#e9dfd6", lineStrong: "#cfc3b9", ink: "#3f3a5c", muted: "#625d7d",
    cyan: "#3e5f78", cyanHi: "#243b4f", cyanDim: "#5a7890",
    waiting: "#8a5200", waitingDim: "#d3a160", red: "#b4383f", green: "#266d40", warning: "#7f5f00",
    violet: "#6d4e9f", violetHi: "#563b86", violetDim: "#a08ec4",
    paper: "#ffffff", bubble: "#fffcf8", edge: 18,
  },
  /* Light mode: warm paper, dark ink, slate chrome. The panel is a paper a
     shade lighter than the page, so white bubbles stand on it as cards. */
  daylight: {
    id: "daylight", label: "Paper (light)", tone: "light",
    bg0: "#f3f0e9", bg1: "#f8f6f0", panel: "#fbf9f4", surfaceHover: "#e9e4d9",
    line: "#ddd6c9", lineStrong: "#b5ab9b", ink: "#1f1d1a", muted: "#5a534b",
    cyan: "#3f5068", cyanHi: "#1f2a3a", cyanDim: "#56657a",
    waiting: "#8f5000", waitingDim: "#c79a5a", red: "#b8262c", green: "#17693a", warning: "#7a5a00",
    violet: "#6a3fc0", violetHi: "#4a2896", violetDim: "#8d72d4",
    paper: "#ffffff", bubble: "#ffffff", edge: 18,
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
