import type { Meta, StoryObj } from "@storybook/vue3";
import RightRail from "./RightRail.vue";
import "../../styles/dashboard.css";

/** The conversation's right rail reordered (2026-12-10): voice, real-time,
 *  tasks, a Settings box with the audio controls you pick, turn history
 *  always at the bottom, and an adjustable width. Simulated with the real
 *  components; see RightRail.vue. */
const meta: Meta<typeof RightRail> = {
  title: "Lab/RightRail",
  component: RightRail,
  render: () => ({
    components: { RightRail },
    template: `<main class="hud" style="padding:24px"><RightRail /></main>`,
  }),
};
export default meta;

/** Drag the rail's left edge to resize; "⚙ Choose…" picks the controls shown. */
export const Proposal: StoryObj<typeof RightRail> = {};
