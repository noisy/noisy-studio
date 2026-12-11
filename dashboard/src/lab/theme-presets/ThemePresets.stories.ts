import type { Meta, StoryObj } from "@storybook/vue3";
import "../../styles/companion-window.css";
import "../../styles/dashboard.css";
import { PRESETS } from "../../theme/presets";
import { BEFORE } from "./before";
import PresetRow from "./PresetRow.vue";

/** Every built-in preset, reviewed on 2026-12-11 (README.md beside this
 *  file: what each one is, what changed and why, and which near-duplicates
 *  to merge).
 *
 *  One row per preset, each wearing its own theme: the conversation, the
 *  list with its waiting counts, the rail's Audio settings, and the widget
 *  opaque and see-through over a white and a black desktop. Each preset on
 *  the whole window is a board in Dashboard/ThemeShowcase. */
const meta: Meta<typeof PresetRow> = {
  title: "Lab/ThemePresets",
  component: PresetRow,
  parameters: { layout: "fullscreen" },
};
export default meta;
type Story = StoryObj<typeof PresetRow>;

/** All of them in picker order: the dark ones first, Classic leading, then
 *  the light ones. */
export const Overview: Story = {
  render: () => ({
    components: { PresetRow },
    setup: () => ({ ids: PRESETS.map((p) => p.id) }),
    template: `<div style="width:max-content"><PresetRow v-for="id in ids" :key="id" :theme="id" /></div>`,
  }),
};

/** The presets the review changed most, each as it was (dashed) above how it
 *  is now. The old look is frozen paint (before.ts), not the current base. */
export const BeforeAfter: Story = {
  render: () => ({
    components: { PresetRow },
    setup: () => ({ rows: PRESETS.filter((p) => BEFORE[p.id]).map((p) => ({ id: p.id, before: BEFORE[p.id] })) }),
    template: `<div style="width:max-content"><template v-for="row in rows" :key="row.id">
      <PresetRow :theme="row.id" :before="row.before" /><PresetRow :theme="row.id" />
    </template></div>`,
  }),
};
