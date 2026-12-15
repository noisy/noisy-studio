/** What only the user can fix, in words. The daemon says which problems are
 * open (`status.attention`, see src/noisy_studio/listener/attention.py) and
 * drops each once it works again; this says what it is, what to do, and where.
 * Everything else that goes wrong is ours to fix and goes to the warnings
 * trail instead (docs/warnings.md). */
import type { SettingsTab } from "./composables/useSettingsNav";

export interface Problem {
  /** What it is: the footer's corner, in place of "Ready". */
  label: string;
  /** What to do about it, one sentence or two short ones. */
  fix: string;
  /** Where in Settings it is fixed, when it is fixed there. */
  settings?: { tab: SettingsTab; button: string };
  /** failed: that part does not work at all. degraded: the rest still does. */
  tone: "failed" | "degraded";
}

const AUDIO = { tab: "AUDIO", button: "Audio settings" } as const;
const KEY = { tab: "SYSTEM", button: "API key" } as const;
const SHORTCUTS = { tab: "HOTKEYS", button: "Shortcuts" } as const;

export const PROBLEMS: Record<string, Problem> = {
  no_microphone: { label: "No microphone", tone: "failed", settings: AUDIO,
    fix: "Connect a microphone, or allow Noisy Studio to use it in macOS Privacy & Security." },
  microphone_stuck: { label: "Microphone is silent", tone: "failed", settings: AUDIO,
    fix: "Reconnect your microphone or pick another one. If it stays silent, restart Noisy Studio." },
  api_key_rejected: { label: "API key refused", tone: "failed", settings: KEY,
    fix: "xAI refused your API key. Check the key and your credits, or paste a new one." },
  history_unsaved: { label: "History not saved", tone: "degraded",
    fix: "Conversations cannot be saved. Free some disk space; saving is retried by itself." },
  settings_unsaved: { label: "Settings not saved", tone: "degraded",
    fix: "Your settings cannot be saved. Free some disk space; saving is retried by itself." },
  input_monitoring_missing: { label: "Shortcuts are off", tone: "degraded", settings: SHORTCUTS,
    fix: "Allow Input Monitoring, so your shortcuts work in every app." },
  accessibility_missing: { label: "Dictation is off", tone: "degraded", settings: SHORTCUTS,
    fix: "Allow Accessibility, so dictated words can be pasted into other apps." },
  shortcut_unreadable: { label: "A shortcut is off", tone: "degraded", settings: SHORTCUTS,
    fix: "A saved shortcut could not be read. Pick its key again." },
  shortcuts_off: { label: "Shortcuts are off", tone: "degraded", settings: SHORTCUTS,
    fix: "Your shortcuts could not be started. Set one again, or restart Noisy Studio." },
};

/** The open problems this build has words for, in the daemon's order. */
export function openProblems(codes: readonly string[] | undefined): Problem[] {
  return (codes ?? []).flatMap((code) => PROBLEMS[code] ?? []);
}
