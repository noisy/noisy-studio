/** A theme's values → every CSS custom property the dashboard reads, each
 *  resolved to a literal colour.
 *
 *  The set is complete, derived tokens included, so a theme applies to any
 *  element - the document root, a preview card, a Storybook frame - and a
 *  derived token never resolves against an outer theme.
 *
 *  Inside a bubble, Bubble.vue swaps the page's ink and meaning colours for
 *  that speaker's own (--you-* / --agent-*). On a tinted bubble they are the
 *  page's; on a paper or solid one they are computed here, the same hues
 *  moved in lightness until they read on the fill. */
import { BASES, type Base } from "./bases";
import { contrast, mix, normalizeHex, readableOn } from "./colour";
import type { Side, SideValues, ThemeValues } from "./types";

/** WCAG AA for body text, with a hair of margin: computed shades land on it. */
const READABLE = 4.6;
/** Ink on a filled bubble: well above AA, like the page's own ink. */
const INK_ON_FILL = 12;
/** A speaker's name on a filled bubble: darker than its quiet text. */
const NAME_ON_FILL = 7;
/** How much of the ink a filled bubble's chips and rules take. */
const CHIP_SHARE = 0.08;
const RULE_SHARE = 0.2;
const MAX_EDGE = 60;
/** How much of the selected row's surface a hovered row takes. */
const ROW_HOVER_SHARE = 0.55;

/** The see-through widget paints a bubble at this share of its surface over
 *  whatever desktop is behind (Companion.vue, .companion-transparent .msg;
 *  theme.spec.ts keeps the two equal). Text on a bubble must read there too. */
export const SEE_THROUGH = 0.94;

/** A bubble's surface as every window can show it: opaque, and see-through
 *  over a white or a black desktop. */
export const bubbleBackgrounds = (surface: string) => [surface, mix(surface, "#ffffff", SEE_THROUGH), mix(surface, "#000000", SEE_THROUGH)];

/** The colours a speaker's bubble paints with. */
export interface SidePalette {
  surface: string; border: string; name: string;
  ink: string; muted: string; chip: string; rule: string;
  cyan: string; green: string; red: string; violet: string; warning: string;
}

export function sidePalette(base: Base, side: SideValues): SidePalette {
  const accent = normalizeHex(side.accent);
  const share = side.strength / 100;
  if (side.bubble === "tint") {
    const surface = mix(accent, base.bubble, share);
    // A stronger tint wants a clearer edge; today's 8% gives today's 22%.
    const edge = Math.min(MAX_EDGE, Math.max(base.edge, 2 * side.strength + 6)) / 100;
    return {
      surface, border: mix(accent, base.line, edge), name: accent,
      // Quiet text lightens (or darkens) as far as a strong tint needs.
      ink: base.ink, muted: readableOn(base.muted, bubbleBackgrounds(surface), READABLE), chip: base.surfaceHover, rule: base.line,
      cyan: base.cyan, green: base.green, red: base.red, violet: base.violet, warning: base.warning,
    };
  }
  const surface = side.bubble === "solid" ? accent : mix(accent, base.paper, share);
  return filledPalette(base, accent, surface);
}

/** A light (or strongly coloured) fill on any page: its own ink, and every
 *  meaning colour in a shade that reads on it. The hue stays - a green chip
 *  is still green - only the lightness moves. */
function filledPalette(base: Base, accent: string, surface: string): SidePalette {
  const ink = readableOn(surface, bubbleBackgrounds(surface), INK_ON_FILL);
  const chip = mix(ink, surface, CHIP_SHARE);
  const rule = mix(ink, surface, RULE_SHARE);
  const on = (color: string, target = READABLE) => readableOn(color, [...bubbleBackgrounds(surface), chip], target);
  return {
    surface, border: surface === accent ? accent : rule, name: on(accent, NAME_ON_FILL),
    ink, muted: on(mix(ink, surface, 0.55)), chip, rule,
    cyan: on(base.cyan), green: on(base.green), red: on(base.red), violet: on(base.violet), warning: on(base.warning),
  };
}

const isLight = (base: Base) => base.tone === "light";

/** Text on a button filled with the accent. */
function onAccent(base: Base, accent: string): string {
  const dark = isLight(base) ? base.ink : base.bg0;
  return contrast(dark, accent) >= contrast("#ffffff", accent) ? dark : "#ffffff";
}

function sideTokens(prefix: Side, palette: SidePalette): Record<string, string> {
  return {
    [`--${prefix}-ink`]: palette.ink, [`--${prefix}-muted`]: palette.muted, [`--${prefix}-name`]: palette.name,
    [`--${prefix}-chip`]: palette.chip, [`--${prefix}-rule`]: palette.rule, [`--${prefix}-cyan`]: palette.cyan,
    [`--${prefix}-green`]: palette.green, [`--${prefix}-red`]: palette.red, [`--${prefix}-violet`]: palette.violet,
    [`--${prefix}-warning`]: palette.warning,
  };
}

export interface ThemeTokens {
  colorScheme: "dark" | "light";
  /** Custom property → #rrggbb. */
  vars: Record<string, string>;
}

export function themeTokens(values: ThemeValues): ThemeTokens {
  const base = BASES[values.base];
  const you = sidePalette(base, values.you);
  const agent = sidePalette(base, values.agent);
  const accent = normalizeHex(values.you.accent);
  const light = isLight(base);
  // "Dim" moves towards the page, yet stays readable: Settings links use it.
  const rowHover = mix(base.surfaceHover, base.bg0, ROW_HOVER_SHARE);
  const accentDim = readableOn(mix(accent, base.bg0, light ? 0.85 : 0.75), [base.panel], READABLE);
  const vars: Record<string, string> = {
    "--bg0": base.bg0, "--bg1": base.bg1, "--panel": base.panel, "--panel-solid": base.panel,
    "--surface-hover": base.surfaceHover, "--line": base.line, "--line-strong": base.lineStrong,
    "--ink": base.ink, "--muted": base.muted,
    // A hovered list row (a selected one takes --surface-hover).
    "--row-hover": rowHover,
    // Ended rows and the Settled count: muted, faded towards the page, yet
    // readable on a hovered row too. A selected ended row reads in --muted.
    "--faint": readableOn(mix(base.muted, base.bg0, light ? 0.85 : 0.72), [base.bg0, rowHover], READABLE),
    "--cyan": base.cyan, "--cyan-hi": base.cyanHi, "--cyan-dim": base.cyanDim,
    "--selected-surface": base.selected ?? mix(base.cyan, light ? base.panel : base.bg1, light ? 0.12 : 0.2),
    "--selection-bg": base.selection ?? mix(base.cyan, base.bg0, light ? 0.22 : 0.4),
    "--selection-ink": light ? base.ink : "#ffffff",
    "--brand-accent": accent, "--brand-accent-dim": accentDim,
    "--amber": accent, "--amber-dim": accentDim,
    "--accent-hover": light ? mix(accent, "#000000", 0.82) : mix(accent, "#ffffff", 0.75),
    "--on-accent": onAccent(base, accent),
    "--accent-surface": you.surface, "--accent-border": you.border,
    "--agent-accent": normalizeHex(values.agent.accent), "--agent-surface": agent.surface, "--agent-border": agent.border,
    "--waiting": base.waiting, "--waiting-dim": base.waitingDim,
    "--red": base.red, "--green": base.green, "--warning": base.warning,
    "--violet": base.violet, "--violet-hi": base.violetHi, "--violet-dim": base.violetDim,
    ...sideTokens("you", you),
    ...sideTokens("agent", agent),
  };
  return { colorScheme: base.tone, vars };
}

/** For a `:style` binding: the tokens, the colour scheme (scrollbars, form
 *  controls) and the page's own paint, so a scoped preview stands alone. */
export function themeStyle(values: ThemeValues): Record<string, string> {
  const { colorScheme, vars } = themeTokens(values);
  return { ...vars, colorScheme, background: vars["--bg0"], color: vars["--ink"] };
}

/** Puts a theme on an element: the document root, or a preview. */
export function applyTheme(element: HTMLElement, values: ThemeValues) {
  const { colorScheme, vars } = themeTokens(values);
  for (const [name, value] of Object.entries(vars)) element.style.setProperty(name, value);
  element.style.colorScheme = colorScheme;
  element.dataset.themeTone = colorScheme;
}
