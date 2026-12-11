import type { Meta, StoryObj } from "@storybook/vue3";
import { useTheme } from "../composables/useTheme";
import { THEME_STATES } from "../storybook/theme.fixture";
import ThemeEditor from "./ThemeEditor.vue";

/** What a theme is made of: the background, each side's accent, and how
 *  each side fills its bubbles. Struck-through swatches would be refused.
 *  Composed in Dashboard/AppearanceSettings. */
const meta: Meta<typeof ThemeEditor> = { title: "Dashboard/ThemeEditor", component: ThemeEditor };
export default meta;
type Story = StoryObj<typeof ThemeEditor>;

const story = (state: (typeof THEME_STATES)[string]): Story => ({
  render: () => {
    useTheme().show(state);
    return { components: { ThemeEditor }, template: `<div style="max-width:420px;padding:16px"><ThemeEditor /></div>` };
  },
});

export const Classic = story(THEME_STATES.presets);
/** Signal: your bubbles solid lime, so Strength is off. */
export const Solid = story({ selected: "signal", draft: null, mine: [] });
/** Daylight: the light background offers each swatch in its darker shade. */
export const Daylight = story({ selected: "daylight", draft: null, mine: [] });
/** Your teal at 22%: the stronger swatches would be refused there. */
export const StrongTint = story(THEME_STATES.strongTint);
/** An old amber accent: applied, with a warning. */
export const Clash = story(THEME_STATES.migrated);
