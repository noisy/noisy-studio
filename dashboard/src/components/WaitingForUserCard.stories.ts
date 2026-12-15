import type { Meta, StoryObj } from "@storybook/vue3";
import type { WaitingForUser } from "../types";
import { waits } from "../storybook/waitingForUser.fixture";
import WaitingForUserCard from "./WaitingForUserCard.vue";

/** The agent is stuck until you act in its own window. Amber: it waits for
 *  you. The choices are numbered like in the agent's window and are not
 *  buttons - the app cannot answer for you. */
const meta: Meta<typeof WaitingForUserCard> = { component: WaitingForUserCard, title: "Dashboard/WaitingForUserCard" };
export default meta;

const WAITS = waits();
const cards = (list: WaitingForUser[], width: number, compact = false): StoryObj<typeof WaitingForUserCard> => ({
  render: () => ({
    components: { WaitingForUserCard },
    setup: () => ({ list, width, compact }),
    template: `<div :style="{ width: width + 'px', padding: '20px', display: 'flex', flexDirection: 'column', gap: '16px', background: 'var(--bg1)' }">
      <WaitingForUserCard v-for="(wait, i) in list" :key="i" :wait="wait" :compact="compact" />
    </div>`,
  }),
});

export const Question = cards([WAITS.question], 620);
export const Plan = cards([WAITS.plan], 620);
export const Permission = cards([WAITS.permission], 620);
/** Several questions in one dialog, long options, and a question of a shape
 *  this version does not know. */
export const Extremes = cards([
  { ...WAITS.question, text: "The migration touches three tables that other services read. Should it run in one transaction during the nightly window, or table by table while everything stays online?", options: ["One transaction, at night", "Table by table, online", "Write both, switch later", "Do not migrate yet"], more: 2 },
  { ...WAITS.question, text: "", options: [] },
  { ...WAITS.permission, text: "" },
], 620);
/** In the widget: no hint line. */
export const Compact = cards(Object.values(WAITS), 320, true);
