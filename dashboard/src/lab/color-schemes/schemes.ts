/** Lab/ColorSchemes: the schemes' names, ideas and logo colours. Their
 *  tokens live in schemes.css (a wrapper-scoped block each, like
 *  [data-accent] in tokens.css); this module reads that file back so the
 *  board can print values and the spec can check them. */
import css from "./schemes.css?raw";

export type SchemeId = "today" | "lift" | "hearth" | "tide" | "signal" | "daylight";

/** The mark's colours: a tile (one colour, or a diagonal gradient) and the
 *  four bars of desktop/build/icon.svg. */
export interface MarkColors { tile: string; tileTo?: string; bars: string }

export interface Scheme {
  id: SchemeId;
  name: string;
  /** One line for the board. */
  idea: string;
  /** How your bubbles and the agent's differ. */
  bubbles: string;
  light: boolean;
  mark: { app: MarkColors; dev: MarkColors };
}

export const SCHEMES: Scheme[] = [
  {
    id: "today", name: "Today", light: false,
    idea: "Main as of 11 Dec: graphite and pastels. The reference.",
    bubbles: "Teal 8% vs periwinkle 5%: nearly the same dark grey.",
    mark: { app: { tile: "#263448", bars: "#b8cff3" }, dev: { tile: "#493a27", bars: "#edc995" } },
  },
  {
    id: "lift", name: "Lift", light: false,
    idea: "Today's graphite with the colours woken up. Cheapest to ship.",
    bubbles: "Aqua vs pink, opposite hues, tinted 18% / 14%.",
    mark: { app: { tile: "#4fd0e6", tileTo: "#f58bd0", bars: "#141519" }, dev: { tile: "#ffd54a", tileTo: "#ffa63d", bars: "#1c1508" } },
  },
  {
    id: "hearth", name: "Hearth", light: false,
    idea: "A warm room: charcoal, cream ink, your words on paper.",
    bubbles: "Light paper vs dark card edged in aqua: lightness.",
    mark: { app: { tile: "#f19ac4", tileTo: "#b23c79", bars: "#fbf3e8" }, dev: { tile: "#f4b54a", tileTo: "#d98d2b", bars: "#2a211b" } },
  },
  {
    id: "tide", name: "Tide", light: false,
    idea: "Deep water instead of grey: neutrals that carry colour.",
    bubbles: "Pink vs aqua on a blue-teal base, tinted 16% / 13%.",
    mark: { app: { tile: "#5ad8e8", tileTo: "#2a7f9e", bars: "#0c1820" }, dev: { tile: "#ffbe55", tileTo: "#e8892c", bars: "#0c1820" } },
  },
  {
    id: "signal", name: "Signal", light: false,
    idea: "The bold one: near-black, full chroma, chat-app bubbles.",
    bubbles: "Solid lime with black ink vs deep magenta.",
    mark: { app: { tile: "#c6f432", bars: "#0b0c10" }, dev: { tile: "#ffb31f", bars: "#0b0c10" } },
  },
  {
    id: "daylight", name: "Daylight", light: true,
    idea: "Light mode: warm paper, white panels, dark ink.",
    bubbles: "Blue tint vs white card edged in plum.",
    mark: { app: { tile: "#2f7be0", tileTo: "#1d55a8", bars: "#ffffff" }, dev: { tile: "#f0b640", tileTo: "#d98a1f", bars: "#2b1a00" } },
  },
];

export const PROPOSALS = SCHEMES.filter((s) => s.id !== "today");

/* ── Reading schemes.css back ─────────────────────────────────────────── */

/** The declarations of every [data-scheme="id"] { ... } block. */
export function parseSchemeTokens(source: string = css): Record<string, Record<string, string>> {
  const out: Record<string, Record<string, string>> = {};
  for (const block of source.matchAll(/\[data-scheme="([a-z]+)"\]\s*\{([^}]*)\}/g)) {
    const body = block[2].replace(/\/\*[\s\S]*?\*\//g, "");
    out[block[1]] = Object.fromEntries(
      [...body.matchAll(/(--[a-z0-9-]+)\s*:\s*([^;]+);/g)].map((m) => [m[1], m[2].trim()]),
    );
  }
  return out;
}

type Rgb = [number, number, number];
const hexRgb = (hex: string): Rgb => {
  let h = hex.replace("#", "");
  if (h.length === 3) h = [...h].map((c) => c + c).join("");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as Rgb;
};
const rgbHex = (rgb: Rgb) => "#" + rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const NAMED: Record<string, string> = { white: "#ffffff", black: "#000000" };

/** A token's colour as #rrggbb, following var() and color-mix(in srgb, ...)
 *  within its own block. Throws on anything else, so a new form is noticed. */
export function resolveColor(tokens: Record<string, string>, value: string, depth = 0): string {
  if (depth > 12) throw new Error(`cycle resolving ${value}`);
  const v = value.trim();
  if (/^#[0-9a-f]{3,6}$/i.test(v)) return rgbHex(hexRgb(v));
  if (NAMED[v]) return NAMED[v];
  const ref = v.match(/^var\((--[a-z0-9-]+)\)$/);
  if (ref) {
    if (!(ref[1] in tokens)) throw new Error(`${ref[1]} is not declared in the block`);
    return resolveColor(tokens, tokens[ref[1]], depth + 1);
  }
  const mix = v.match(/^color-mix\(in srgb,\s*(.+?)(?:\s+(\d+)%)?,\s*(.+?)(?:\s+(\d+)%)?\)$/);
  if (mix) {
    const [, a, pa, b, pb] = mix;
    const p = pa ? Number(pa) / 100 : pb ? 1 - Number(pb) / 100 : 0.5;
    const A = hexRgb(resolveColor(tokens, a, depth + 1));
    const B = hexRgb(resolveColor(tokens, b, depth + 1));
    return rgbHex(A.map((c, i) => c * p + B[i] * (1 - p)) as Rgb);
  }
  throw new Error(`cannot resolve "${value}"`);
}

/** Every colour token of a scheme, resolved. */
export function schemeColors(id: SchemeId, source: string = css): Record<string, string> {
  const tokens = parseSchemeTokens(source)[id];
  if (!tokens) throw new Error(`no block for ${id}`);
  return Object.fromEntries(Object.keys(tokens).filter((k) => k.startsWith("--")).map((k) => [k, resolveColor(tokens, tokens[k])]));
}

const channel = (c: number) => { const s = c / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
const luminance = (hex: string) => { const [r, g, b] = hexRgb(hex).map(channel); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };

/** WCAG 2 contrast ratio. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** OKLCH hue in degrees - perceptual, unlike HSL's. */
export function oklchHue(hex: string): number {
  const [r, g, b] = hexRgb(hex).map(channel);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return ((Math.atan2(B, A) * 180) / Math.PI + 360) % 360;
}

export function hueGap(a: string, b: string): number {
  const d = Math.abs(oklchHue(a) - oklchHue(b)) % 360;
  return Math.min(d, 360 - d);
}
