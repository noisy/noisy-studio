import type { Meta, StoryObj } from "@storybook/vue3";
import "../styles/dashboard.css";
import RealtimeToggle from "./RealtimeToggle.vue";

const meta: Meta<typeof RealtimeToggle> = {
  component: RealtimeToggle,
  title: "Dashboard/RealtimeToggle",
  render: (args) => ({
    components: { RealtimeToggle },
    setup: () => ({ args }),
    // A railbox in the conversation frame's rail.
    template: `<main class="hud" style="width:300px;max-width:100%;padding:24px"><section class="railbox"><div class="railtitle">Live voice</div><RealtimeToggle v-bind="args" /></section></main>`,
  }),
};
export default meta;

/** Nobody live: one click and Grok takes the mic for this conversation. */
export const Idle: StoryObj<typeof RealtimeToggle> = { args: { here: false, elsewhere: "", disabled: false } };

/** Grok is live on this conversation: the plate is lit, the button ends it. */
export const LiveHere: StoryObj<typeof RealtimeToggle> = { args: { here: true, elsewhere: "", disabled: false } };

/** Grok is live on another conversation: it can only be in one, so the button moves it. */
export const LiveElsewhere: StoryObj<typeof RealtimeToggle> = { args: { here: false, elsewhere: "mri", disabled: false } };

/** The voice service is offline: nothing to start. */
export const Offline: StoryObj<typeof RealtimeToggle> = { args: { here: false, elsewhere: "", disabled: true } };
