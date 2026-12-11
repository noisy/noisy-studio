/** The theme in use, kept in localStorage and painted on the document root.
 *
 *  The desktop app's dashboard and floating widget are two windows on one
 *  origin: they share localStorage, and a change in one reaches the other as
 *  a `storage` event. The whole state - the Custom draft included - lives
 *  under one key, so an edit in Settings shows in the widget at once, and
 *  both windows come back with it after a restart.
 *
 *  The rules are in theme/store.ts; this file only connects them to a
 *  storage and to something to paint. */
import { computed, shallowRef } from "vue";
import { checkTheme, type ThemeIssue } from "../theme/checks";
import * as store from "../theme/store";
import { applyTheme } from "../theme/tokens";
import type { ThemeEdit, ThemeValues } from "../theme/types";

type ThemeStorage = Pick<Storage, "getItem" | "setItem">;

export interface ThemeControllerOptions {
  storage: ThemeStorage | null;
  /** Paints the values: on the document root in the app. */
  apply: (values: ThemeValues) => void;
  newId?: () => string;
}

export function createThemeController({ storage, apply, newId = () => store.newThemeId() }: ThemeControllerOptions) {
  const state = shallowRef(store.loadState(storage));
  const active = computed(() => store.activeValues(state.value));

  function write(next: store.ThemeState) {
    try { storage?.setItem(store.THEME_STORAGE_KEY, store.serialize(next)); }
    catch { /* Storage unavailable: the theme still applies in this window. */ }
  }
  function commit(next: store.ThemeState) {
    if (next === state.value) return;
    state.value = next;
    apply(store.activeValues(next));
    write(next);
  }

  return {
    state: computed(() => state.value),
    active,
    entries: computed(() => store.themeEntries(state.value)),
    selected: computed(() => store.selectedTheme(state.value)),
    /** True while an unsaved Custom is showing. */
    isCustom: computed(() => state.value.draft !== null),
    /** What the checks say about what is showing (warnings, for a theme kept
     *  from before the rules). */
    issues: computed<ThemeIssue[]>(() => checkTheme(active.value)),

    /** Paints the current state; on first run, stores a migrated accent choice. */
    start() {
      apply(active.value);
      let stored: string | null = null;
      try { stored = storage?.getItem(store.THEME_STORAGE_KEY) ?? null; } catch { /* unavailable */ }
      if (stored === null && state.value !== store.INITIAL_STATE) write(state.value);
    },
    select(id: string) { commit(store.select(state.value, id)); },
    /** Applies the change, or refuses it and says why. */
    edit(patch: ThemeEdit): store.Outcome {
      const outcome = store.edit(state.value, patch);
      if (outcome.ok) commit(outcome.state);
      return outcome;
    },
    discard() { commit(store.discard(state.value)); },
    /** Saves the draft under a name; returns why not, or null. */
    saveDraft(name: string): string | null {
      const problem = store.nameProblem(state.value, name);
      if (problem) return problem;
      commit(store.saveDraft(state.value, name, newId()));
      return null;
    },
    overwriteSelected() { commit(store.overwriteSelected(state.value)); },
    rename(id: string, name: string): string | null {
      const problem = store.nameProblem(state.value, name, id);
      if (problem) return problem;
      commit(store.rename(state.value, id, name));
      return null;
    },
    remove(id: string) { commit(store.remove(state.value, id)); },
    nameProblem: (name: string, exceptId?: string) => store.nameProblem(state.value, name, exceptId),

    /** Another window changed the stored theme (or cleared storage). */
    receive(event: Pick<StorageEvent, "key">) {
      if (event.key !== store.THEME_STORAGE_KEY && event.key !== null) return;
      state.value = store.loadState(storage);
      apply(active.value);
    },
    /** Storybook: show a given state without touching storage. */
    show(next: store.ThemeState) {
      state.value = next;
      apply(active.value);
    },
  };
}

export type ThemeController = ReturnType<typeof createThemeController>;

function browserStorage(): ThemeStorage | null {
  try { return window.localStorage; } catch { return null; }
}

let app: ThemeController | null = null;

/** The app's theme: localStorage, painted on <html>. */
export function useTheme(): ThemeController {
  app ??= createThemeController({
    storage: browserStorage(),
    apply: (values) => applyTheme(document.documentElement, values),
  });
  return app;
}

let listening = false;
function receive(event: StorageEvent) { useTheme().receive(event); }

/** Called once per window before mounting, so the first paint is themed. */
export function initializeTheme() {
  useTheme().start();
  if (listening || typeof window === "undefined") return;
  window.addEventListener("storage", receive);
  listening = true;
}
if (import.meta.hot) import.meta.hot.dispose(() => window.removeEventListener("storage", receive));
