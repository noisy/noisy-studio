/** Theme states for stories: shown with useTheme().show(), never stored. */
import { presetById } from "../theme/presets";
import { INITIAL_STATE, MIGRATED_THEME_ID, MIGRATED_THEME_NAME, type ThemeState } from "../theme/store";
import type { ThemeValues } from "../theme/types";

const values = (id: string) => presetById(id)!.values;
const hearthStronger: ThemeValues = { ...values("hearth"), agent: { ...values("hearth").agent, accent: "#e9a6d6", strength: 16 } };
const nightShift: ThemeValues = { ...values("tide"), you: { accent: "#c6f432", bubble: "solid", strength: 0 } };

export const THEME_STATES: Record<string, ThemeState> = {
  /** Nobody chose anything: Classic. */
  presets: INITIAL_STATE,
  /** Hearth with the agent in orchid, tinted 16%: unsaved. */
  custom: { selected: "hearth", draft: hearthStronger, mine: [] },
  /** Two themes of yours, one of them showing. */
  saved: {
    selected: "mine-night",
    draft: null,
    mine: [
      { id: "mine-night", name: "Night shift", values: nightShift },
      { id: "mine-warm", name: "Warm orchid", values: hearthStronger },
    ],
  },
  /** Classic with your teal at 22%: near as strong as it reads. */
  strongTint: { selected: "classic", draft: { ...values("classic"), you: { ...values("classic").you, strength: 22 } }, mine: [] },
  /** An amber accent kept from the old picker: on the waiting colour. */
  migrated: {
    selected: MIGRATED_THEME_ID,
    draft: null,
    mine: [{ id: MIGRATED_THEME_ID, name: MIGRATED_THEME_NAME, values: { ...values("classic"), you: { ...values("classic").you, accent: "#e2bd88" } } }],
  },
};
