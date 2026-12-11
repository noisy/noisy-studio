/** Themes as state: built-in presets, the user's saved themes, and at most
 *  one unsaved Custom draft. Pure functions over plain data - no DOM, no
 *  storage - so every rule is testable on its own. `useTheme` adapts it to
 *  localStorage and the document.
 *
 *  - A built-in preset is never modified.
 *  - Changing any value makes a Custom draft based on the selected theme;
 *    it applies at once. Changing it back to the theme's values drops it.
 *  - The draft can be saved under a name (it becomes yours), saved over the
 *    theme of yours it is based on, or discarded (its theme comes back).
 *  - Choosing a theme discards the draft.
 *  - A change that would make text unreadable is refused, not applied. */
import { BASES, BASE_IDS, type BaseId } from "./bases";
import { AA, checkTheme, errorsIn, type ThemeIssue } from "./checks";
import { fromOklch, isHex, mix, normalizeHex, readableOn, toOklch } from "./colour";
import { counterpart, DEFAULT_PRESET, LEGACY_ACCENTS, PRESETS, presetById } from "./presets";
import { bubbleBackgrounds } from "./tokens";
import { BUBBLE_STYLES, MAX_STRENGTH, type BubbleStyle, type Side, type SideValues, type ThemeEdit, type ThemeValues } from "./types";

export interface SavedTheme { id: string; name: string; values: ThemeValues }

export interface ThemeState {
  /** A preset id or a saved theme's id. */
  selected: string;
  /** The unsaved Custom, based on `selected`; it is what shows while it exists. */
  draft: ThemeValues | null;
  mine: SavedTheme[];
}

export interface ThemeEntry { id: string; name: string; builtIn: boolean; values: ThemeValues; idea?: string }

export const INITIAL_STATE: ThemeState = { selected: DEFAULT_PRESET, draft: null, mine: [] };

/** A result: the next state, and what the checks said about it. Refused
 *  changes return the state unchanged with `ok: false`. */
export interface Outcome { ok: boolean; state: ThemeState; issues: ThemeIssue[] }

const SIDES: Side[] = ["you", "agent"];
export const MAX_NAME = 40;

/* ── Reading the state ─────────────────────────────────────────────── */

export function themeEntries(state: ThemeState): ThemeEntry[] {
  return [
    ...PRESETS.map((p) => ({ id: p.id, name: p.name, builtIn: true, values: p.values, idea: p.idea })),
    ...state.mine.map((t) => ({ id: t.id, name: t.name, builtIn: false, values: t.values })),
  ];
}

export const findTheme = (state: ThemeState, id: string) => themeEntries(state).find((t) => t.id === id);

/** The selected theme; a missing one reads as the default preset. */
export function selectedTheme(state: ThemeState): ThemeEntry {
  return findTheme(state, state.selected) ?? findTheme(INITIAL_STATE, DEFAULT_PRESET)!;
}

export const activeValues = (state: ThemeState): ThemeValues => state.draft ?? selectedTheme(state).values;

export function sameValues(a: ThemeValues, b: ThemeValues): boolean {
  return a.base === b.base && SIDES.every((s) =>
    a[s].accent === b[s].accent && a[s].bubble === b[s].bubble && a[s].strength === b[s].strength);
}

/* ── Changing it ───────────────────────────────────────────────────── */

export function select(state: ThemeState, id: string): ThemeState {
  if (!findTheme(state, id)) return state;
  return { ...state, selected: id, draft: null };
}

/** Changes one or more values of what is showing. The result is a Custom
 *  draft, unless it equals the selected theme again. */
export function edit(state: ThemeState, patch: ThemeEdit): Outcome {
  const current = activeValues(state);
  const next = applyEdit(current, patch);
  const issues = checkTheme(next);
  // Judged on what the change breaks: a theme stored before a rule
  // tightened can still be edited, and fixed.
  const before = new Set(errorsIn(checkTheme(current)).map((i) => i.code));
  if (errorsIn(issues).some((i) => !before.has(i.code))) return { ok: false, state, issues };
  const basis = selectedTheme(state).values;
  return { ok: true, state: { ...state, draft: sameValues(next, basis) ? null : next }, issues };
}

/** The values with a patch applied. A new base of the other tone (dark to
 *  light) brings each accent along: its family's shade for that tone, or
 *  the same hue made readable there. */
export function applyEdit(values: ThemeValues, patch: ThemeEdit): ThemeValues {
  const next: ThemeValues = {
    base: patch.base ?? values.base,
    you: normaliseSide({ ...values.you, ...patch.you }),
    agent: normaliseSide({ ...values.agent, ...patch.agent }),
  };
  if (patch.base && patch.base !== values.base) {
    for (const side of SIDES) {
      if (patch[side]?.accent) continue;
      next[side] = { ...next[side], accent: fitAccent(next[side], next.base) };
      next[side] = { ...next[side], accent: settleAccent(next, side) };
    }
  }
  return next;
}

/** Which errors belong to a side: its bubble, its chips, its accent as text. */
const SIDE_CODES: Record<Side, RegExp> = { you: /--you-|--accent-surface|brand-accent|--on-accent/, agent: /--agent-/ };
const STEPS = 24;

/** Last resort for a new base: move the accent's lightness away from the
 *  page, a step at a time, until that side's own text passes every check
 *  (a solid lime bubble taken to paper must darken until its ink reads). */
function settleAccent(values: ThemeValues, side: Side): string {
  const failing = (accent: string) => errorsIn(checkTheme({ ...values, [side]: { ...values[side], accent } })).some((i) => SIDE_CODES[side].test(i.code));
  const start = values[side].accent;
  if (!failing(start)) return start;
  const light = BASES[values.base].tone === "light";
  const color = toOklch(start);
  for (let i = 1; i <= STEPS; i += 1) {
    const l = light ? color.l * (1 - i / STEPS) : color.l + ((1 - color.l) * i) / STEPS;
    const candidate = fromOklch({ ...color, l });
    if (!failing(candidate)) return candidate;
  }
  return start;
}

/** The accent on a new base: readable on the page, and as the name on its
 *  own tinted bubble, see-through included (the bubble's colour moves with
 *  the accent, hence a few rounds). */
function fitAccent(side: SideValues, baseId: BaseId): string {
  const base = BASES[baseId];
  let accent = counterpart(side.accent, base.tone) ?? side.accent;
  for (let round = 0; round < 6; round += 1) {
    const backgrounds = [base.bg0, base.panel];
    if (side.bubble === "tint") backgrounds.push(...bubbleBackgrounds(mix(accent, base.bubble, side.strength / 100)));
    const next = readableOn(accent, backgrounds, AA + 0.1);
    if (next === accent) break;
    accent = next;
  }
  return accent;
}

export function discard(state: ThemeState): ThemeState {
  return { ...state, draft: null };
}

/** Why a name cannot be used, or null. Names are unique, built-in included. */
export function nameProblem(state: ThemeState, name: string, exceptId?: string): string | null {
  const clean = cleanName(name);
  if (!clean) return "Give the theme a name.";
  if (clean.length > MAX_NAME) return `Keep the name under ${MAX_NAME} characters.`;
  const taken = themeEntries(state).some((t) => t.id !== exceptId && t.name.toLowerCase() === clean.toLowerCase());
  return taken ? `There is already a theme called "${clean}".` : null;
}

export const cleanName = (name: string) => name.replace(/\s+/g, " ").trim();

/** Saves the draft as a new theme of yours and selects it. */
export function saveDraft(state: ThemeState, name: string, id: string): ThemeState {
  if (!state.draft || nameProblem(state, name)) return state;
  const theme: SavedTheme = { id, name: cleanName(name), values: state.draft };
  return { selected: id, draft: null, mine: [...state.mine, theme] };
}

/** Writes the draft over the saved theme it is based on. Presets refuse. */
export function overwriteSelected(state: ThemeState): ThemeState {
  const target = state.mine.find((t) => t.id === state.selected);
  if (!state.draft || !target) return state;
  return { ...state, draft: null, mine: state.mine.map((t) => (t === target ? { ...t, values: state.draft! } : t)) };
}

export function rename(state: ThemeState, id: string, name: string): ThemeState {
  if (!state.mine.some((t) => t.id === id) || nameProblem(state, name, id)) return state;
  return { ...state, mine: state.mine.map((t) => (t.id === id ? { ...t, name: cleanName(name) } : t)) };
}

/** Deletes a theme of yours. If it was selected, the built-in theme it stood
 *  on takes its place; an unsaved draft stays. */
export function remove(state: ThemeState, id: string): ThemeState {
  const theme = state.mine.find((t) => t.id === id);
  if (!theme) return state;
  const selected = state.selected === id ? theme.values.base : state.selected;
  return { ...state, selected, mine: state.mine.filter((t) => t !== theme) };
}

export function newThemeId(now = Date.now(), random = Math.random()): string {
  return `mine-${now.toString(36)}${Math.floor(random * 36 ** 4).toString(36)}`;
}

/* ── Storage ───────────────────────────────────────────────────────── */

export const THEME_STORAGE_KEY = "noisy-studio.theme";
const STORAGE_VERSION = 1;

export function serialize(state: ThemeState): string {
  return JSON.stringify({ version: STORAGE_VERSION, ...state });
}

const clampStrength = (n: unknown) => (typeof n === "number" && Number.isFinite(n) ? Math.min(MAX_STRENGTH, Math.max(0, Math.round(n))) : 0);

function normaliseSide(raw: SideValues): SideValues {
  return { accent: normalizeHex(raw.accent), bubble: raw.bubble, strength: clampStrength(raw.strength) };
}

/** Stored values are untrusted: anything malformed is dropped, not guessed. */
export function parseValues(raw: unknown): ThemeValues | null {
  const v = raw as Partial<ThemeValues> | null;
  if (!v || !BASE_IDS.includes(v.base as BaseId)) return null;
  const sides = SIDES.map((s) => {
    const side = v[s] as Partial<SideValues> | undefined;
    if (!side || !isHex(side.accent) || !BUBBLE_STYLES.includes(side.bubble as BubbleStyle)) return null;
    return normaliseSide(side as SideValues);
  });
  if (sides.includes(null)) return null;
  return { base: v.base as BaseId, you: sides[0]!, agent: sides[1]! };
}

/** The stored state, or null when it is missing or unreadable. */
export function parseState(raw: string | null): ThemeState | null {
  if (!raw) return null;
  let data: { selected?: unknown; draft?: unknown; mine?: unknown };
  try { data = JSON.parse(raw); } catch { return null; }
  if (!data || typeof data !== "object") return null;
  const mine: SavedTheme[] = [];
  for (const t of Array.isArray(data.mine) ? data.mine : []) {
    const values = parseValues(t?.values);
    const name = typeof t?.name === "string" ? cleanName(t.name).slice(0, MAX_NAME) : "";
    if (!values || !name || typeof t.id !== "string" || mine.some((m) => m.id === t.id)) continue;
    mine.push({ id: t.id, name, values });
  }
  const state: ThemeState = { selected: DEFAULT_PRESET, draft: parseValues(data.draft), mine };
  if (typeof data.selected === "string" && findTheme(state, data.selected)) state.selected = data.selected;
  return state;
}

/* ── Migration from the accent picker (until 2026-12-11) ──────────── */

export const LEGACY_ACCENT_KEY = "noisy-studio.accent";
export const LEGACY_AGENT_ACCENT_KEY = "noisy-studio.agent-accent";
export const MIGRATED_THEME_ID = "mine-migrated";
export const MIGRATED_THEME_NAME = "My colours";

/** The accent picker stored a palette name per side, and only when you
 *  picked one. A stored name is a choice: it is kept, on Classic's graphite
 *  (the look it was made on), as a theme of yours called "My colours". An
 *  absent one takes Classic's. If nothing differs from Classic, you simply
 *  get Classic. The id is fixed, so the dashboard and the widget, migrating
 *  at the same moment, reach the same state. */
export function migrateLegacy(userAccent: string | null, agentAccent: string | null): ThemeState {
  const classic = presetById(DEFAULT_PRESET)!.values;
  const pick = (name: string | null, fallback: string) => (name && LEGACY_ACCENTS[name]) || fallback;
  const values: ThemeValues = {
    ...classic,
    you: { ...classic.you, accent: pick(userAccent, classic.you.accent) },
    agent: { ...classic.agent, accent: pick(agentAccent, classic.agent.accent) },
  };
  if (sameValues(values, classic)) return INITIAL_STATE;
  return { selected: MIGRATED_THEME_ID, draft: null, mine: [{ id: MIGRATED_THEME_ID, name: MIGRATED_THEME_NAME, values }] };
}

/** What a reader of `storage` should show: the stored state, else the
 *  migrated accent choice, else Classic. Never throws. */
export function loadState(storage: Pick<Storage, "getItem"> | null): ThemeState {
  const read = (key: string) => { try { return storage?.getItem(key) ?? null; } catch { return null; } };
  const stored = read(THEME_STORAGE_KEY);
  if (stored !== null) return parseState(stored) ?? INITIAL_STATE;
  return migrateLegacy(read(LEGACY_ACCENT_KEY), read(LEGACY_AGENT_ACCENT_KEY));
}
