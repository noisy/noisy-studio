import type { Meta, StoryObj } from "@storybook/vue3";
import { useTheme } from "../composables/useTheme";
import { THEME_STATES } from "../storybook/theme.fixture";
import ThemePicker from "./ThemePicker.vue";

/** The theme list alone: built-in themes, yours, and an unsaved Custom.
 *  Composed with the editor and the preview in Dashboard/AppearanceSettings. */
const meta: Meta<typeof ThemePicker> = { title: "Dashboard/ThemePicker", component: ThemePicker };
export default meta;
type Story = StoryObj<typeof ThemePicker>;

const story = (key: keyof typeof THEME_STATES): Story => ({
  render: () => {
    useTheme().show(THEME_STATES[key]);
    return { components: { ThemePicker }, template: `<div style="max-width:760px;padding:16px"><ThemePicker /></div>` };
  },
});

export const BuiltIn = story("presets");
export const Custom = story("custom");
export const Yours = story("saved");
