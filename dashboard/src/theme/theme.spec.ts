import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { BASES, BASE_IDS, MEANINGS } from "./bases";
import { checkTheme } from "./checks";
import { contrast, hueGap, toOklch } from "./colour";
import { PRESETS, presetById, SWATCHES, swatchesFor } from "./presets";
import { bubbleBackgrounds, SEE_THROUGH, themeTokens } from "./tokens";
import type { ThemeValues } from "./types";

const describeIssues = (values: ThemeValues) => checkTheme(values).map((i) => `${i.level} ${i.code}`);

describe("built-in themes", () => {
  it("has one per base, each standing on its own", () => {
    expect(PRESETS.map((p) => [p.id, p.values.base])).toEqual(BASE_IDS.map((id) => [id, id]));
  });

  it("lists the dark ones first, Classic leading, then the light ones", () => {
    const tones = PRESETS.map((p) => BASES[p.values.base].tone);
    // "dark" sorts before "light": sorted means no light one among the dark.
    expect([PRESETS[0].id, tones]).toEqual(["classic", [...tones].sort()]);
  });

  it.each(PRESETS.map((p) => p.id))("%s: every text reaches AA and both accents keep 30° from every meaning", (id) => {
    expect(describeIssues(presetById(id)!.values)).toEqual([]);
  });

  it("documents why Classic's agent left periwinkle: 19° from the thinking violet", () => {
    expect(hueGap("#adb6f5", BASES.classic.violet)).toBeLessThan(20);
    expect(checkTheme({ ...presetById("classic")!.values, agent: { accent: "#adb6f5", bubble: "tint", strength: 5 } })
      .map((i) => i.code)).toContain("hue:agent:violet");
  });
});

describe("meaning colours", () => {
  const ACCENTS = ["#ff0000", "#e2bd88", "#00ff00", "#8a2be2", "#ffffff"];

  it.each(BASE_IDS)("%s: no accent and no bubble style recolours waiting, mute, speaking or thinking", (base) => {
    const meanings = (values: ThemeValues) => {
      const { vars } = themeTokens(values);
      return MEANINGS.map((m) => vars[`--${m === "waiting" ? "waiting" : m}`]);
    };
    const reference = meanings(presetById(base)!.values);
    for (const accent of ACCENTS) {
      for (const bubble of ["tint", "paper", "solid"] as const) {
        const values: ThemeValues = { base, you: { accent, bubble, strength: 30 }, agent: { accent, bubble, strength: 30 } };
        expect(meanings(values), `${accent} ${bubble}`).toEqual(reference);
      }
    }
  });

  it("keeps --amber the accent's legacy alias, never the waiting colour", () => {
    for (const p of PRESETS) {
      const { vars } = themeTokens(p.values);
      expect(vars["--amber"], p.id).toBe(vars["--brand-accent"]);
    }
  });
});

describe("bubbles", () => {
  it("fills a paper or solid bubble with its own ink and readable meaning shades", () => {
    for (const id of ["hearth", "signal"]) {
      const { vars } = themeTokens(presetById(id)!.values);
      for (const m of ["green", "red", "violet", "warning", "cyan", "muted"]) {
        expect(contrast(vars[`--you-${m}`], vars["--you-chip"]), `${id} ${m}`).toBeGreaterThanOrEqual(4.5);
      }
      expect(contrast(vars["--you-ink"], vars["--accent-surface"]), id).toBeGreaterThanOrEqual(7);
    }
  });

  it("gives a tinted bubble the page's own ink", () => {
    const { vars } = themeTokens(presetById("lift")!.values);
    expect([vars["--you-ink"], vars["--agent-green"]]).toEqual([vars["--ink"], vars["--green"]]);
  });

  // OKLab distance ×100. Your bubbles and the agent's must differ at a glance,
  // mostly in lightness: it survives colour-blindness and the see-through
  // widget, where 6% of the desktop shows through and costs a little.
  const oklab = (hex: string) => { const { l, c, h } = toOklch(hex); const r = (h * Math.PI) / 180; return [l, c * Math.cos(r), c * Math.sin(r)]; };
  const deltaE = (a: string, b: string) => { const [p, q] = [oklab(a), oklab(b)]; return 100 * Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]); };

  it.each(PRESETS.map((p) => p.id))("%s: your bubbles and the agent's are ΔE 8 apart, 7.5 in the see-through widget", (id) => {
    const { vars } = themeTokens(presetById(id)!.values);
    const [you, agent] = [bubbleBackgrounds(vars["--accent-surface"]), bubbleBackgrounds(vars["--agent-surface"])];
    const [opaque, ...seeThrough] = you.map((surface, i) => deltaE(surface, agent[i]));
    expect([opaque >= 8, Math.min(...seeThrough) >= 7.5], `ΔE ${opaque.toFixed(1)}, see-through ${Math.min(...seeThrough).toFixed(1)}`).toEqual([true, true]);
  });

  it("tells Classic's speakers apart: your teal card, the agent's quiet one (they were 8% and 5%, all but equal)", () => {
    const { vars } = themeTokens(presetById("classic")!.values);
    expect([vars["--accent-surface"], vars["--agent-surface"]]).toEqual(["#2b3a3c", "#1b1d21"]);
  });
});

describe("accent swatches", () => {
  // Contrast also depends on the bubble's style and strength: the editor
  // refuses what fails there, and greys such a swatch out. What a base
  // offers must at least keep its hue clear and read as text on the page.
  it.each(PRESETS.map((p) => p.id))("%s: every swatch it offers keeps clear of its meanings and reads as text on the page", (id) => {
    const preset = presetById(id)!;
    for (const { hex } of swatchesFor(preset.values.base)) {
      for (const side of ["you", "agent"] as const) {
        const values = { ...preset.values, [side]: { accent: hex, bubble: "tint" as const, strength: 8 } };
        expect(describeIssues(values), `${side} ${hex}`).toEqual([]);
      }
    }
  });

  it("offers a real choice on every base, light included", () => {
    expect(BASE_IDS.map((id) => [id, swatchesFor(id).length >= 6])).toEqual(BASE_IDS.map((id) => [id, true]));
  });

  it("has a shade of each family for both tones, lime aside (as a tint on paper it goes olive)", () => {
    expect(SWATCHES.filter((s) => !s.light).map((s) => s.id)).toEqual(["lime"]);
  });
});

describe("the see-through widget", () => {
  it("is judged at the share it really paints a bubble at (Companion.vue)", () => {
    const vue = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "../components/Companion.vue"), "utf8");
    const share = vue.match(/companion-transparent \.msg \{ background:color-mix\(in srgb, var\(--message-surface\) (\d+)%/)?.[1];
    expect(Number(share) / 100).toBe(SEE_THROUGH);
  });
});

describe("tokens.css", () => {
  // Vitest blanks CSS imports (even ?raw), so the spec reads the file itself.
  const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "../styles/tokens.css"), "utf8");
  const root = Object.fromEntries([...css.matchAll(/(--[a-z0-9-]+)\s*:\s*(#[0-9a-f]{6})\s*;/gi)].map((m) => [m[1], m[2].toLowerCase()]));

  it("paints Classic before the app runs: its :root equals the Classic theme, token for token", () => {
    expect(root).toEqual(themeTokens(presetById("classic")!.values).vars);
  });

  it("has no per-accent blocks left: one theme model", () => {
    expect(css).not.toMatch(/data-(agent-)?accent/);
  });
});
