import type { Meta, StoryObj } from "@storybook/vue3";
import RealtimeNaming from "./RealtimeNaming.vue";
import RealtimeNamingApp from "./RealtimeNamingApp.vue";
import "../../styles/dashboard.css";

/** Naming and switching a real-time session: three proposals on one
 *  conversation (2026-12-10). Krzysztof picks one; it goes into the real
 *  components and this board is deleted. See RealtimeNaming.vue. */
const meta: Meta<typeof RealtimeNaming> = {
  title: "Lab/RealtimeNaming",
  component: RealtimeNaming,
  render: (args) => ({
    components: { RealtimeNaming },
    setup: () => ({ args }),
    template: `<main class="hud" style="padding:24px"><RealtimeNaming v-bind="args" /></main>`,
  }),
};
export default meta;

/** A: "⚡ Start real-time" button, the full explanation in its tooltip. */
export const A: StoryObj<typeof RealtimeNaming> = { args: { variant: "A" } };

/** B: a "Real-time [Off | On]" switch with ⓘ in the panel - like Focus | ADHD. Recommended. */
export const B: StoryObj<typeof RealtimeNaming> = { args: { variant: "B" } };

/** C: a short "⚡ Real-time" button and a banner above the conversation. */
export const C: StoryObj<typeof RealtimeNaming> = { args: { variant: "C" } };

/** All three, one under another, to compare. */
export const AllThree: StoryObj<typeof RealtimeNaming> = {
  render: () => ({
    components: { RealtimeNaming },
    template: `<main class="hud" style="padding:24px;display:grid;gap:28px">
      <div v-for="v in ['A','B','C']" :key="v"><h3 style="margin:0 0 8px;font:600 14px var(--sans);color:var(--ink)">Variant {{ v }}</h3><RealtimeNaming :variant="v" /></div>
    </main>`,
  }),
};

/** The whole product: the conversation list, the header, the conversation and
 *  its rail. Click another conversation to switch; pick A / B / C at the top. */
export const InTheApp: StoryObj<typeof RealtimeNaming> = {
  render: () => ({
    components: { RealtimeNamingApp },
    template: `<main class="hud" style="padding:24px"><RealtimeNamingApp /></main>`,
  }),
};
