import type { Meta, StoryObj } from "@storybook/vue3";
import "../../styles/companion-window.css";
import "../../styles/dashboard.css";
import { NEW_PRESET_IDS } from "./newPresets";
import PresetRow from "./PresetRow.vue";

/** Seven proposed presets, four dark and three light, for Krzysztof to
 *  choose from (README.md beside this file: each one's idea, palette, how
 *  it tells the two speakers apart, and the palette it was adapted from).
 *
 *  One row per preset, each wearing its own theme: the conversation, the
 *  list with its waiting counts, the rail's Audio settings, and the widget
 *  opaque and see-through over a white and a black desktop. Each preset on
 *  the whole window is a board in Dashboard/ThemeShowcase (Velvet, Fjord,
 *  Grove, Inkwell, Porcelain, Linen, Vellum). */
const meta: Meta<typeof PresetRow> = {
  title: "Lab/ThemePresets",
  component: PresetRow,
  parameters: { layout: "fullscreen" },
};
export default meta;
type Story = StoryObj<typeof PresetRow>;

/** All seven, dark first. */
export const Overview: Story = {
  render: () => ({
    components: { PresetRow },
    setup: () => ({ ids: NEW_PRESET_IDS }),
    template: `<div style="width:max-content"><PresetRow v-for="id in ids" :key="id" :theme="id" /></div>`,
  }),
};

/** One preset's row, to look at it alone. */
export const One: Story = {
  args: { theme: "velvet" },
  argTypes: { theme: { control: "select", options: [...NEW_PRESET_IDS] } },
};
