import type { Meta, StoryObj } from "@storybook/vue3";
import IntentTicker from "./IntentTicker.vue";

export default { title: "Dashboard/IntentTicker", component: IntentTicker } satisfies Meta<typeof IntentTicker>;
type Story = StoryObj<typeof IntentTicker>;
export const Pending: Story = { args: { labels: ["Tab order", "Microphone"], offline: false, failure: "" } };
export const Queued: Story = { args: { ...Pending.args, offline: true } };
export const Refused: Story = { args: { labels: [], offline: true, failure: "Replay · Voice service offline. Reconnect and try again." } };
