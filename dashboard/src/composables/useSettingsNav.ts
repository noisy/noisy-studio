import { ref } from "vue";

/** Settings' tabs. AUDIO is first: it's what gets touched mid-session. */
export const SETTINGS_TABS = ["AUDIO", "SOUNDS", "HOTKEYS", "APPEARANCE", "SPEECH", "SYSTEM"] as const;
export type SettingsTab = (typeof SETTINGS_TABS)[number];

// One per window: whether Settings is open, and the tab a shortcut asked for.
const open = ref(false);
let requested: SettingsTab | null = null;

/** Opening Settings from anywhere - the header's Settings opens it plainly,
 * the rail's cog opens it on Audio, whichever tab comes first. */
export function useSettingsNav() {
  return {
    open,
    openAt(tab: SettingsTab) {
      requested = tab;
      open.value = true;
    },
    /** The tab an openAt asked for, once; null when Settings was opened plainly. */
    takeRequestedTab(): SettingsTab | null {
      const tab = requested;
      requested = null;
      return tab;
    },
  };
}
