/** Colour arithmetic for themes: sRGB hex, WCAG contrast and OKLCH.
 *
 *  Themes resolve every token to a literal #rrggbb here, in TypeScript, so
 *  the contrast checks see the very numbers the page paints - for the
 *  built-in presets in the spec and for a user's edit in the browser. */

export type Rgb = [number, number, number];

const HEX = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i;

export function isHex(value: unknown): value is string {
  return typeof value === "string" && HEX.test(value.trim());
}

export function hexRgb(hex: string): Rgb {
  let h = hex.trim().replace("#", "");
  if (h.length === 3) h = [...h].map((c) => c + c).join("");
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as Rgb;
}

const clampByte = (v: number) => Math.min(255, Math.max(0, Math.round(v)));
export const rgbHex = (rgb: Rgb) => "#" + rgb.map((v) => clampByte(v).toString(16).padStart(2, "0")).join("");

/** #rrggbb, lower case: the one spelling stored and compared. */
export const normalizeHex = (hex: string) => rgbHex(hexRgb(hex));

/** `share` of a over b, as CSS color-mix(in srgb, a share, b) computes it. */
export function mix(a: string, b: string, share: number): string {
  const A = hexRgb(a);
  const B = hexRgb(b);
  return rgbHex(A.map((c, i) => c * share + B[i] * (1 - share)) as Rgb);
}

const toLinear = (c: number) => { const s = c / 255; return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; };
const fromLinear = (c: number) => 255 * (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

export function luminance(hex: string): number {
  const [r, g, b] = hexRgb(hex).map(toLinear);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG 2 contrast ratio, 1-21. */
export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** OKLCH: perceptual lightness (0-1), chroma and hue in degrees. */
export interface Oklch { l: number; c: number; h: number }

export function toOklch(hex: string): Oklch {
  const [r, g, b] = hexRgb(hex).map(toLinear);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s;
  const A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s;
  const B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
  return { l: L, c: Math.hypot(A, B), h: ((Math.atan2(B, A) * 180) / Math.PI + 360) % 360 };
}

function oklchLinear({ l, c, h }: Oklch): Rgb {
  const A = c * Math.cos((h * Math.PI) / 180);
  const B = c * Math.sin((h * Math.PI) / 180);
  const l_ = (l + 0.3963377774 * A + 0.2158037573 * B) ** 3;
  const m_ = (l - 0.1055613458 * A - 0.0638541728 * B) ** 3;
  const s_ = (l - 0.0894841775 * A - 1.291485548 * B) ** 3;
  return [
    4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
    -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
    -0.0041960863 * l_ - 0.7034186147 * m_ + 1.707614701 * s_,
  ];
}

const EPS = 1e-4;
const inGamut = (rgb: Rgb) => rgb.every((v) => v >= -EPS && v <= 1 + EPS);

/** Back to sRGB. Out of gamut, chroma gives way and hue and lightness stay. */
export function fromOklch(color: Oklch): string {
  let lo = 0;
  let hi = color.c;
  if (!inGamut(oklchLinear(color))) {
    for (let i = 0; i < 24; i += 1) {
      const mid = (lo + hi) / 2;
      if (inGamut(oklchLinear({ ...color, c: mid }))) lo = mid; else hi = mid;
    }
    color = { ...color, c: lo };
  }
  return rgbHex(oklchLinear(color).map((v) => fromLinear(Math.min(1, Math.max(0, v)))) as Rgb);
}

export const oklchHue = (hex: string) => toOklch(hex).h;

/** Degrees between two hues, 0-180. */
export function hueGap(a: string, b: string): number {
  const d = Math.abs(oklchHue(a) - oklchHue(b)) % 360;
  return Math.min(d, 360 - d);
}

/** Below this OKLCH chroma a colour reads as grey and its hue means nothing:
 *  silver never "looks like" the thinking violet whatever its angle says. */
export const NEUTRAL_CHROMA = 0.04;

/** The same hue, lighter or darker, until it reads at `target` on every
 *  background given: towards white on dark backgrounds, black on light. */
export function readableOn(color: string, backgrounds: string[], target: number): string {
  const worst = (c: string) => Math.min(...backgrounds.map((bg) => contrast(c, bg)));
  if (worst(color) >= target) return normalizeHex(color);
  const darkBackground = Math.max(...backgrounds.map(luminance)) < 0.18;
  const start = toOklch(color);
  const STEPS = 100;
  for (let i = 1; i <= STEPS; i += 1) {
    const l = darkBackground ? start.l + ((1 - start.l) * i) / STEPS : start.l * (1 - i / STEPS);
    const candidate = fromOklch({ ...start, l });
    if (worst(candidate) >= target) return candidate;
  }
  return darkBackground ? "#ffffff" : "#000000";
}
