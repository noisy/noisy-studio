import { describe, expect, it } from "vitest";
import { checkTheme } from "./checks";
import { LEGACY_ACCENTS, PRESETS, presetById } from "./presets";
import {
  activeValues, discard, edit, INITIAL_STATE, loadState, migrateLegacy, MIGRATED_THEME_ID, nameProblem,
  overwriteSelected, parseState, remove, rename, saveDraft, select, selectedTheme, serialize,
  THEME_STORAGE_KEY, LEGACY_ACCENT_KEY, LEGACY_AGENT_ACCENT_KEY, type ThemeState,
} from "./store";

const preset = (id: string) => presetById(id)!.values;

/** Applies an edit that must succeed. */
function edited(state: ThemeState, patch: Parameters<typeof edit>[1]) {
  const outcome = edit(state, patch);
  expect(outcome.issues.filter((i) => i.level === "error")).toEqual([]);
  expect(outcome.ok).toBe(true);
  return outcome.state;
}

const storageWith = (entries: Record<string, string>) => ({ getItem: (key: string) => entries[key] ?? null });

describe("from a preset to a theme of your own", () => {
  it("starts on Classic", () => {
    expect([INITIAL_STATE.selected, activeValues(INITIAL_STATE)]).toEqual(["classic", preset("classic")]);
  });

  it("turns a change of one value into a Custom based on the preset, which itself never changes", () => {
    const state = edited(select(INITIAL_STATE, "tide"), { agent: { strength: 25 } });
    expect([state.selected, state.draft?.agent.strength, activeValues(state).you, preset("tide").agent.strength])
      .toEqual(["tide", 25, preset("tide").you, 13]);
  });

  it("drops the Custom when the value goes back to the preset's", () => {
    const custom = edited(select(INITIAL_STATE, "tide"), { agent: { strength: 25 } });
    expect(edited(custom, { agent: { strength: 13 } }).draft).toBeNull();
  });

  it("brings the preset back on discard", () => {
    const custom = edited(select(INITIAL_STATE, "lift"), { you: { accent: "#8fb8ff" } });
    expect(activeValues(discard(custom))).toEqual(preset("lift"));
  });

  it("discards the Custom when another theme is chosen", () => {
    const custom = edited(INITIAL_STATE, { base: "tide" });
    expect([select(custom, "signal").draft, activeValues(select(custom, "signal"))]).toEqual([null, preset("signal")]);
  });

  it("saves the Custom under a name: it becomes yours, selected, with the values shown", () => {
    const custom = edited(select(INITIAL_STATE, "hearth"), { agent: { accent: "#e9a6d6" } });
    const saved = saveDraft(custom, "  Night   shift ", "mine-1");
    expect(saved).toEqual({
      selected: "mine-1", draft: null,
      mine: [{ id: "mine-1", name: "Night shift", values: { ...preset("hearth"), agent: { ...preset("hearth").agent, accent: "#e9a6d6" } } }],
    });
    expect(selectedTheme(saved)).toMatchObject({ name: "Night shift", builtIn: false });
  });

  it("edits a theme of yours as a Custom too, and can save it back over it", () => {
    const mine = saveDraft(edited(INITIAL_STATE, { you: { strength: 20 } }), "Mine", "mine-1");
    const custom = edited(mine, { agent: { strength: 15 } });
    expect(mine.mine[0].values.agent.strength).toBe(5);
    const overwritten = overwriteSelected(custom);
    expect([overwritten.draft, overwritten.mine[0].values.agent.strength, overwritten.mine[0].values.you.strength]).toEqual([null, 15, 20]);
  });

  it("never saves over a built-in theme", () => {
    const custom = edited(INITIAL_STATE, { you: { strength: 20 } });
    expect(overwriteSelected(custom)).toBe(custom);
  });
});

describe("names", () => {
  const mine = saveDraft(edited(INITIAL_STATE, { you: { strength: 20 } }), "Night shift", "mine-1");

  it("refuses an empty name, a taken one (built-in included, any case) and an overlong one", () => {
    expect([nameProblem(mine, "   "), nameProblem(mine, "classic"), nameProblem(mine, "NIGHT SHIFT"), nameProblem(mine, "x".repeat(41))])
      .toEqual(["Give the theme a name.", 'There is already a theme called "classic".', 'There is already a theme called "NIGHT SHIFT".', "Keep the name under 40 characters."]);
  });

  it("saves nothing under a refused name", () => {
    const custom = edited(mine, { agent: { strength: 9 } });
    expect(saveDraft(custom, "Lift", "mine-2")).toBe(custom);
  });

  it("renames a theme of yours, its own name in another case included", () => {
    expect(rename(rename(mine, "mine-1", "Late"), "mine-1", "LATE").mine[0].name).toBe("LATE");
    expect(rename(mine, "mine-1", "Daylight")).toBe(mine);
  });

  it("does not rename a built-in theme", () => {
    expect(rename(mine, "classic", "Mine")).toBe(mine);
  });
});

describe("deleting", () => {
  it("falls back to the built-in theme yours stood on, when it was selected", () => {
    const mine = saveDraft(edited(select(INITIAL_STATE, "tide"), { you: { strength: 20 } }), "Mine", "mine-1");
    expect([remove(mine, "mine-1").selected, remove(mine, "mine-1").mine]).toEqual(["tide", []]);
  });

  it("keeps the selection when another theme was showing", () => {
    const mine = select(saveDraft(edited(INITIAL_STATE, { you: { strength: 20 } }), "Mine", "mine-1"), "signal");
    expect(remove(mine, "mine-1").selected).toBe("signal");
  });

  it("does not delete a built-in theme", () => {
    expect(remove(INITIAL_STATE, "classic")).toBe(INITIAL_STATE);
  });
});

describe("refusing unreadable text", () => {
  it("refuses an accent that would not read on the page, says why, and changes nothing", () => {
    const daylight = select(INITIAL_STATE, "daylight");
    const outcome = edit(daylight, { you: { accent: "#9fd8ff" } });
    expect(outcome.ok).toBe(false);
    expect(outcome.state).toBe(daylight);
    expect(outcome.issues.find((i) => i.code === "--brand-accent|--bg0")?.message)
      .toMatch(/^Your accent as text on the page would read at 1\.\d\d:1; text needs 4\.5:1\.$/);
  });

  it("refuses a tint so strong your own name fades into it: 40% teal on Classic", () => {
    const outcome = edit(INITIAL_STATE, { you: { strength: 40 } });
    expect([outcome.ok, outcome.issues.filter((i) => i.level === "error").map((i) => i.message)])
      .toEqual([false, ["Your name on your bubble in the see-through widget would read at 3.14:1; text needs 4.5:1."]]);
  });

  it("lets a weaker tint through, its quiet text lightened to stay readable", () => {
    const state = edited(INITIAL_STATE, { you: { strength: 22 } });
    expect(activeValues(state).you).toEqual({ accent: "#80d1cb", bubble: "tint", strength: 22 });
  });

  it("applies an accent close to a meaning colour, with a warning", () => {
    const outcome = edit(INITIAL_STATE, { you: { accent: "#e2bd88" } });
    expect([outcome.ok, outcome.issues.map((i) => `${i.level} ${i.code}`)]).toEqual([true, ["warning hue:you:waiting", "warning hue:you:warning"]]);
  });

  it("computes readable ink for a solid bubble, whatever the accent", () => {
    for (const accent of ["#4fd0e6", "#ff6ec7", "#8fb8ff", "#c8cdd6"]) {
      expect(edit(INITIAL_STATE, { you: { accent, bubble: "solid" } }).ok, accent).toBe(true);
    }
  });
});

describe("changing the base", () => {
  it("brings a swatch accent along to the light base as the same family's darker shade", () => {
    const state = edited(INITIAL_STATE, { base: "daylight" });
    expect([activeValues(state).you.accent, activeValues(state).agent.accent]).toEqual(["#00665f", "#9a2c89"]);
  });

  it("and back to a dark one", () => {
    const state = edited(edited(INITIAL_STATE, { base: "daylight" }), { base: "classic" });
    expect(state.draft).toBeNull();
  });

  it("can take every built-in theme to every base", () => {
    const refused = PRESETS.flatMap((from) => PRESETS.map((to) => ({ from: from.id, to: to.id, ok: edit(select(INITIAL_STATE, from.id), { base: to.values.base }).ok })))
      .filter((r) => !r.ok).map((r) => `${r.from} -> ${r.to}`);
    expect(refused).toEqual([]);
  });

  it("darkens a solid lime taken to paper until its ink reads, see-through too", () => {
    const you = activeValues(edited(select(INITIAL_STATE, "signal"), { base: "daylight" })).you;
    expect([you.bubble, you.accent]).toEqual(["solid", "#576e00"]);
  });

  it("darkens an accent of no family until it reads on paper, keeping its hue", () => {
    const state = edited(select(INITIAL_STATE, "tide"), { base: "daylight" });
    const pink = activeValues(state).you.accent;
    expect(pink).not.toBe(preset("tide").you.accent);
    expect(edit(state, {}).ok).toBe(true);
  });
});

describe("storage", () => {
  it("round-trips the whole state, the unsaved Custom included", () => {
    const state = saveDraft(edited(select(INITIAL_STATE, "hearth"), { you: { strength: 12 } }), "Warm", "mine-1");
    const withDraft = edited(state, { agent: { bubble: "paper" } });
    expect(parseState(serialize(withDraft))).toEqual(withDraft);
  });

  it("reads Classic from anything unreadable, never throwing", () => {
    expect([
      loadState(storageWith({ [THEME_STORAGE_KEY]: "{not json" })),
      loadState(storageWith({ [THEME_STORAGE_KEY]: "[]" })),
      loadState({ getItem: () => { throw new Error("denied"); } }),
      loadState(null),
    ]).toEqual([INITIAL_STATE, INITIAL_STATE, INITIAL_STATE, INITIAL_STATE]);
  });

  it("drops malformed themes and an unknown selection, keeping the rest", () => {
    const good = { id: "mine-1", name: "Good", values: preset("lift") };
    const raw = JSON.stringify({
      selected: "mine-gone",
      draft: { base: "nowhere" },
      mine: [good, { id: "mine-2", name: "Bad", values: { ...preset("lift"), you: { accent: "red" } } }, { id: "mine-3", name: "", values: preset("tide") }, good],
    });
    expect(parseState(raw)).toEqual({ selected: "classic", draft: null, mine: [good] });
  });

  it("keeps a stored strength in range", () => {
    const raw = JSON.stringify({ selected: "classic", draft: { ...preset("classic"), you: { accent: "#80D1CB", bubble: "tint", strength: 400 } }, mine: [] });
    expect(parseState(raw)?.draft?.you).toEqual({ accent: "#80d1cb", bubble: "tint", strength: 40 });
  });
});

describe("migrating the accent picker's choice", () => {
  it("gives Classic to someone who never picked an accent", () => {
    expect(loadState(storageWith({}))).toEqual(INITIAL_STATE);
  });

  it("gives Classic to someone who picked teal, the old default and Classic's own", () => {
    expect(migrateLegacy("teal", null)).toEqual(INITIAL_STATE);
  });

  it("keeps a picked accent as a theme of yours on Classic's graphite: amber, which clashes with waiting, with a warning", () => {
    const state = loadState(storageWith({ [LEGACY_ACCENT_KEY]: "amber" }));
    expect(state).toEqual({
      selected: MIGRATED_THEME_ID, draft: null,
      mine: [{ id: MIGRATED_THEME_ID, name: "My colours", values: { ...preset("classic"), you: { ...preset("classic").you, accent: "#e2bd88" } } }],
    });
  });

  it("keeps both sides when both were picked, periwinkle included", () => {
    const values = selectedTheme(migrateLegacy("rose", "periwinkle")).values;
    expect([values.you.accent, values.agent.accent, values.base]).toEqual(["#ecaabd", "#adb6f5", "classic"]);
  });

  it.each(Object.keys(LEGACY_ACCENTS))("keeps %s, on either side, readable everywhere: hue clashes warn, contrast never fails", (name) => {
    for (const values of [selectedTheme(migrateLegacy(name, null)).values, selectedTheme(migrateLegacy(null, name)).values]) {
      expect(checkTheme(values).filter((i) => i.level === "error").map((i) => i.message)).toEqual([]);
    }
  });

  it("ignores a name it does not know", () => {
    expect(migrateLegacy("chartreuse", null)).toEqual(INITIAL_STATE);
  });

  it("prefers the new key once it exists", () => {
    const stored = serialize(select(INITIAL_STATE, "tide"));
    expect(loadState(storageWith({ [THEME_STORAGE_KEY]: stored, [LEGACY_ACCENT_KEY]: "amber", [LEGACY_AGENT_ACCENT_KEY]: "rose" })).selected).toBe("tide");
  });
});
