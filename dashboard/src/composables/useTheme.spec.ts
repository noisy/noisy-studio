import { afterEach, describe, expect, it, vi } from "vitest";
import { presetById } from "../theme/presets";
import { LEGACY_ACCENT_KEY, THEME_STORAGE_KEY } from "../theme/store";
import type { ThemeValues } from "../theme/types";
import { createThemeController, initializeTheme, useTheme } from "./useTheme";

/** One origin's localStorage, shared by the windows made over it. */
function sharedStorage(initial: Record<string, string> = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => { data.set(key, value); },
  };
}

/** A window: a controller over the shared storage, recording what it paints. */
function openWindow(storage: ReturnType<typeof sharedStorage>, ids: string[] = ["mine-a", "mine-b"]) {
  const painted: ThemeValues[] = [];
  const theme = createThemeController({ storage, apply: (v) => painted.push(v), newId: () => ids.shift()! });
  theme.start();
  return { theme, painted, last: () => painted[painted.length - 1] };
}

const preset = (id: string) => presetById(id)!.values;

describe("a theme in one window", () => {
  it("paints the stored theme when it starts", () => {
    const storage = sharedStorage();
    openWindow(storage).theme.select("hearth");
    expect(openWindow(storage).last()).toEqual(preset("hearth"));
  });

  it("applies an edit at once, as a Custom kept in storage", () => {
    const storage = sharedStorage();
    const w = openWindow(storage);
    w.theme.select("tide");
    w.theme.edit({ you: { strength: 25 } });
    expect([w.theme.isCustom.value, w.last().you.strength, JSON.parse(storage.getItem(THEME_STORAGE_KEY)!).draft.you.strength]).toEqual([true, 25, 25]);
  });

  it("neither paints nor stores a refused edit", () => {
    const storage = sharedStorage();
    const w = openWindow(storage);
    const before = [w.painted.length, storage.getItem(THEME_STORAGE_KEY)];
    expect(w.theme.edit({ you: { strength: 40 } }).ok).toBe(false);
    expect([w.painted.length, storage.getItem(THEME_STORAGE_KEY)]).toEqual(before);
  });

  it("saves, renames and deletes a theme of yours, and refuses a taken name", () => {
    const w = openWindow(sharedStorage());
    w.theme.edit({ agent: { strength: 12 } });
    expect(w.theme.saveDraft("Signal")).toBe('There is already a theme called "Signal".');
    expect(w.theme.saveDraft("Evening")).toBeNull();
    expect(w.theme.rename("mine-a", "Late evening")).toBeNull();
    expect([w.theme.selected.value.name, w.theme.isCustom.value]).toEqual(["Late evening", false]);
    w.theme.remove("mine-a");
    expect([w.theme.selected.value.id, w.last()]).toEqual(["classic", preset("classic")]);
  });

  it("keeps working when storage refuses to save", () => {
    const storage = { getItem: () => null, setItem: () => { throw new Error("quota"); } };
    const painted: ThemeValues[] = [];
    const theme = createThemeController({ storage, apply: (v) => painted.push(v) });
    theme.select("signal");
    expect(painted.at(-1)).toEqual(preset("signal"));
  });
});

describe("the dashboard and the widget, two windows on one origin", () => {
  it("survives a restart: a saved theme and an unsaved Custom both come back", () => {
    const storage = sharedStorage();
    const before = openWindow(storage);
    before.theme.select("hearth");
    before.theme.edit({ you: { strength: 10 } });
    before.theme.saveDraft("Paper ten");
    before.theme.edit({ agent: { bubble: "paper" } });
    const after = openWindow(storage);
    expect([after.theme.selected.value.name, after.theme.isCustom.value, after.last()]).toEqual(["Paper ten", true, before.last()]);
  });

  it("shows an edit in the other window when the storage event arrives", () => {
    const storage = sharedStorage();
    const dashboard = openWindow(storage);
    const widget = openWindow(storage);
    dashboard.theme.select("daylight");
    dashboard.theme.edit({ agent: { strength: 6 } });
    widget.theme.receive({ key: THEME_STORAGE_KEY });
    expect([widget.last(), widget.theme.isCustom.value]).toEqual([dashboard.last(), true]);
  });

  it("ignores other keys, and goes back to Classic when storage is cleared", () => {
    const storage = sharedStorage();
    const dashboard = openWindow(storage);
    const widget = openWindow(storage);
    dashboard.theme.select("signal");
    widget.theme.receive({ key: "noisy-studio.audio-cues" });
    expect(widget.last()).toEqual(preset("classic"));
    widget.theme.receive({ key: THEME_STORAGE_KEY });
    storage.data.clear();
    widget.theme.receive({ key: null });
    expect(widget.last()).toEqual(preset("classic"));
  });

  it("migrates an old accent choice once, to the same theme in both windows", () => {
    const storage = sharedStorage({ [LEGACY_ACCENT_KEY]: "rose" });
    const dashboard = openWindow(storage);
    const widget = openWindow(storage);
    const stored = JSON.parse(storage.getItem(THEME_STORAGE_KEY)!);
    expect([dashboard.theme.selected.value.name, widget.theme.selected.value.id, stored.selected, dashboard.last().you.accent])
      .toEqual(["My colours", "mine-migrated", "mine-migrated", "#ecaabd"]);
  });

  it("stores nothing for someone who never chose: Classic needs no key", () => {
    const storage = sharedStorage();
    openWindow(storage);
    expect(storage.getItem(THEME_STORAGE_KEY)).toBeNull();
  });
});

describe("the app's theme", () => {
  afterEach(() => {
    localStorage.clear();
    useTheme().receive({ key: null });
  });

  it("paints <html>: tokens, colour scheme and tone", () => {
    initializeTheme();
    useTheme().select("daylight");
    const root = document.documentElement;
    expect([root.style.getPropertyValue("--bg0"), root.style.colorScheme, root.dataset.themeTone]).toEqual(["#f3f0e9", "light", "light"]);
  });

  it("follows another window through the real storage event", () => {
    initializeTheme();
    localStorage.setItem(THEME_STORAGE_KEY, JSON.stringify({ selected: "signal", draft: null, mine: [] }));
    window.dispatchEvent(new StorageEvent("storage", { key: THEME_STORAGE_KEY }));
    expect([useTheme().selected.value.id, document.documentElement.style.getPropertyValue("--brand-accent")]).toEqual(["signal", "#c6f432"]);
  });

  it("paints even when localStorage is unavailable", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => { throw new Error("denied"); });
    useTheme().select("tide");
    vi.restoreAllMocks();
    expect(document.documentElement.style.getPropertyValue("--bg0")).toBe("#0c1820");
  });
});
