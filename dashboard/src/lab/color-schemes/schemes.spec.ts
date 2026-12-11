import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { PROPOSALS, SCHEMES, contrast, hueGap, parseSchemeTokens, schemeColors as colorsIn, type SchemeId } from "./schemes";

// Vitest blanks CSS imports (even ?raw), so the spec reads the file itself.
const SOURCE = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "schemes.css"), "utf8");
const schemeColors = (id: SchemeId) => colorsIn(id, SOURCE);

const AA = 4.5;
const MEANINGS = ["--waiting", "--red", "--green", "--violet", "--warning"];
const ACCENTS = ["--brand-accent", "--agent-accent"];
/** A filled user bubble brings its own ink (schemes.css --you-*). */
const FILLED: SchemeId[] = ["hearth", "signal"];
const blocks = parseSchemeTokens(SOURCE);

/** Pairs below AA, as "fg on bg 3.9", so a failure names the pair. */
function belowAA(id: SchemeId, pairs: [string, string][]) {
  const c = schemeColors(id);
  return pairs
    .map(([fg, bg]) => ({ fg, bg, ratio: contrast(c[fg], c[bg]) }))
    .filter((p) => p.ratio < AA)
    .map((p) => `${p.fg} on ${p.bg} ${p.ratio.toFixed(2)}`);
}

describe("Lab/ColorSchemes tokens", () => {
  it("has a block for every scheme on the board", () => {
    expect(Object.keys(blocks).sort()).toEqual(SCHEMES.map((s) => s.id).sort());
  });

  it("declares every token in every block, derived ones too", () => {
    const required = Object.keys(blocks.today);
    for (const s of SCHEMES) expect(required.filter((k) => !(k in blocks[s.id])), s.id).toEqual([]);
  });

  it("keeps meaning colours literal, so no accent can recolour them", () => {
    for (const s of SCHEMES) {
      const derived = MEANINGS.filter((k) => !/^#[0-9a-f]{6}$/i.test(blocks[s.id][k]));
      expect(derived, s.id).toEqual([]);
    }
  });

  it("keeps --amber the accent's alias, never the waiting colour", () => {
    for (const s of SCHEMES) expect(blocks[s.id]["--amber"], s.id).toBe("var(--brand-accent)");
  });
});

describe("Lab/ColorSchemes contrast (WCAG AA, 4.5:1)", () => {
  const SURFACES = ["--bg0", "--bg1", "--panel", "--surface-hover"];

  it.each(SCHEMES.map((s) => s.id))("%s: body and quiet text on every surface", (id) => {
    const bubbles = FILLED.includes(id) ? ["--agent-surface"] : ["--accent-surface", "--agent-surface"];
    const pairs = ["--ink", "--muted"].flatMap((fg) => [...SURFACES, ...bubbles].map((bg) => [fg, bg] as [string, string]));
    expect(belowAA(id, pairs)).toEqual([]);
  });

  it.each(SCHEMES.map((s) => s.id))("%s: meaning colours and chrome as small text, also on the selected row", (id) => {
    const pairs = [...MEANINGS, "--cyan"].flatMap((fg) => ["--bg0", "--surface-hover"].map((bg) => [fg, bg] as [string, string]));
    expect(belowAA(id, pairs)).toEqual([]);
  });

  it.each(SCHEMES.map((s) => s.id))("%s: each speaker's name on its own bubble", (id) => {
    const you: [string, string] = FILLED.includes(id) ? ["--you-name", "--accent-surface"] : ["--brand-accent", "--accent-surface"];
    expect(belowAA(id, [you, ["--agent-accent", "--agent-surface"]])).toEqual([]);
  });

  it.each(FILLED)("%s: inside the filled bubble, ink and every meaning chip", (id) => {
    const text = ["--you-ink", "--you-muted", "--you-name"].map((fg) => [fg, "--accent-surface"] as [string, string]);
    const chips = ["--you-green", "--you-red", "--you-violet", "--you-cyan", "--you-warning", "--you-muted"].map((fg) => [fg, "--you-chip"] as [string, string]);
    expect(belowAA(id, [...text, ...chips])).toEqual([]);
  });
});

describe("Lab/ColorSchemes hue separation", () => {
  it.each(PROPOSALS.map((s) => s.id))("%s: both accents keep 30° of OKLCH hue from every meaning colour", (id) => {
    const c = schemeColors(id);
    const close = ACCENTS.flatMap((a) => MEANINGS.filter((m) => m !== "--warning")
      .map((m) => ({ a, m, gap: hueGap(c[a], c[m]) })))
      .filter((p) => p.gap < 30)
      .map((p) => `${p.a} ~ ${p.m} ${p.gap.toFixed(0)}°`);
    expect(close).toEqual([]);
  });

  it("documents why today needs this: its agent periwinkle sits within 20° of the thinking violet", () => {
    const c = schemeColors("today");
    expect(hueGap(c["--agent-accent"], c["--violet"])).toBeLessThan(20);
  });
});
