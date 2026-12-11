/** What makes a theme acceptable, checked on the painted numbers.
 *
 *  - Text reaches WCAG AA, 4.5:1, wherever the theme puts it: ink and muted
 *    text on every surface and bubble, the meaning colours and the chrome
 *    as small text, each speaker's name on its own bubble, every chip inside
 *    a filled bubble, and both accents where they are used as text.
 *    A failure is an ERROR: the editor refuses the change.
 *  - An accent keeps 30° of OKLCH hue from every meaning colour, or your
 *    bubbles start to read as "waiting" or "thinking". A clash is a
 *    WARNING: the change applies (an old saved accent may clash) and the
 *    editor says so. Built-in themes have none (theme.spec.ts).
 *
 *  The spec runs this on every built-in theme; the editor runs it on every
 *  edit. One rule, so a preset and a user's theme are judged alike. */
import { BASES, MEANINGS, MEANING_LABELS, type Base } from "./bases";
import { contrast, hueGap, NEUTRAL_CHROMA, toOklch } from "./colour";
import { bubbleBackgrounds, themeTokens } from "./tokens";
import type { Side, ThemeValues } from "./types";

export const AA = 4.5;
export const HUE_GAP = 30;

export interface ThemeIssue {
  level: "error" | "warning";
  /** Stable, for tests: "fg|bg" for contrast, "hue:<side>:<meaning>" for hue. */
  code: string;
  message: string;
}

const WHO: Record<Side, { owner: string; bubble: string }> = {
  you: { owner: "Your", bubble: "your bubble" },
  agent: { owner: "The agent's", bubble: "the agent's bubble" },
};

/** `bubble`: the background is a bubble's surface, which the see-through
 *  widget also shows over the desktop. */
interface Pair { fg: string; bg: string; what: string; on: string; bubble?: boolean }

/** Truncated, never rounded up: 4.49 must not print as "4.5". */
const ratio = (n: number) => `${(Math.floor(n * 100) / 100).toFixed(2)}:1`;

function pagePairs(): Pair[] {
  const surfaces: [string, string][] = [["bg0", "the page"], ["bg1", "a card"], ["panel", "a panel"], ["surface-hover", "the selected row"]];
  const text: [string, string][] = [["ink", "Text"], ["muted", "Quiet text"]];
  const small: [string, string][] = [
    ...MEANINGS.map((m) => [m, MEANING_LABELS[m].replace(/^the /, "The ")] as [string, string]),
    ["cyan", "The chrome"],
  ];
  return [
    ...text.flatMap(([fg, what]) => surfaces.map(([bg, on]) => ({ fg: `--${fg}`, bg: `--${bg}`, what, on }))),
    ...small.flatMap(([fg, what]) => [["bg0", "the page"], ["surface-hover", "the selected row"]].map(([bg, on]) => ({ fg: `--${fg}`, bg: `--${bg}`, what, on }))),
    { fg: "--faint", bg: "--bg0", what: "Faded text (ended rows)", on: "the page" },
    { fg: "--faint", bg: "--row-hover", what: "Faded text (ended rows)", on: "a hovered row" },
  ];
}

function accentPairs(): Pair[] {
  return [
    { fg: "--brand-accent", bg: "--bg0", what: "Your accent as text", on: "the page" },
    { fg: "--brand-accent", bg: "--panel", what: "Your accent as text", on: "a panel" },
    { fg: "--brand-accent-dim", bg: "--panel", what: "Links", on: "a panel" },
    { fg: "--on-accent", bg: "--brand-accent", what: "A button's label", on: "your accent" },
    { fg: "--agent-accent", bg: "--panel", what: "The agent's accent as text", on: "a panel" },
  ];
}

function bubblePairs(values: ThemeValues, side: Side): Pair[] {
  const p = `--${side}`;
  const surface = side === "you" ? "--accent-surface" : "--agent-surface";
  const { owner, bubble } = WHO[side];
  const filled = values[side].bubble !== "tint";
  const pairs: Pair[] = [
    { fg: `${p}-ink`, bg: surface, what: "Text", on: bubble, bubble: true },
    { fg: `${p}-muted`, bg: surface, what: "Quiet text", on: bubble, bubble: true },
    { fg: `${p}-name`, bg: surface, what: `${owner} name`, on: bubble, bubble: true },
  ];
  if (filled) {
    for (const m of ["muted", "cyan", "green", "red", "violet", "warning"]) {
      pairs.push({ fg: `${p}-${m}`, bg: `${p}-chip`, what: "A status chip", on: bubble });
    }
  }
  return pairs;
}

export function checkTheme(values: ThemeValues): ThemeIssue[] {
  const base = BASES[values.base];
  const { vars } = themeTokens(values);
  const pairs = [...pagePairs(), ...accentPairs(), ...bubblePairs(values, "you"), ...bubblePairs(values, "agent")];
  const issues: ThemeIssue[] = [];
  const seen = new Set<string>();
  for (const { fg, bg, what, on, bubble } of pairs) {
    const opaque = contrast(vars[fg], vars[bg]);
    const r = bubble ? Math.min(...bubbleBackgrounds(vars[bg]).map((b) => contrast(vars[fg], b))) : opaque;
    const code = `${fg}|${bg}`;
    if (r >= AA || seen.has(code)) continue;
    seen.add(code);
    const where = r < opaque ? `${on} in the see-through widget` : on;
    issues.push({ level: "error", code, message: `${what} on ${where} would read at ${ratio(r)}; text needs ${AA}:1.` });
  }
  for (const side of ["you", "agent"] as const) issues.push(...hueClashes(base, values, side));
  return issues;
}

function hueClashes(base: Base, values: ThemeValues, side: Side): ThemeIssue[] {
  const accent = values[side].accent;
  if (toOklch(accent).c < NEUTRAL_CHROMA) return [];
  return MEANINGS
    .map((m) => ({ m, gap: hueGap(accent, base[m]) }))
    .filter(({ gap }) => gap < HUE_GAP)
    .map(({ m, gap }) => ({
      level: "warning" as const,
      code: `hue:${side}:${m}`,
      message: `${WHO[side].owner} accent is ${Math.round(gap)}° from ${MEANING_LABELS[m]}: ${side === "you" ? "your" : "its"} bubbles may read as that meaning.`,
    }));
}

export const errorsIn = (issues: ThemeIssue[]) => issues.filter((i) => i.level === "error");

