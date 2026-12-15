import type { Meta, StoryObj } from "@storybook/vue3";
import { h } from "vue";
import MockRail from "./MockRail.vue";
import type { Mode } from "./model";
import type { Variant } from "./rowView";
import "../../styles/dashboard.css";

/** Who you hear while several conversations talk: the mic's one always,
 *  plus the ones you pick; the rest wait (amber), the hand-muted stay red.
 *  Clickable mocks - not wired into AgentTabs or the daemon. */
const meta: Meta = { title: "Lab/WhoYouHear", parameters: { layout: "fullscreen" } };
export default meta;
type Story = StoryObj;

const caption = (text: string) =>
  h("div", { style: "font:700 9px var(--mono, monospace); letter-spacing:.18em; color:var(--muted); margin:0 0 10px;" }, text);
const board = (columns: ReturnType<typeof h>[]) =>
  h("div", { style: "display:flex; flex-wrap:wrap; gap:48px; align-items:flex-start; padding:24px; background:var(--bg0); min-height:100vh; box-sizing:border-box;" }, columns);
type RailProps = { variant: Variant; width?: number; picked?: string[]; folded?: string[]; mode?: Mode; idle?: boolean };
const column = (label: string, props: RailProps) => h("div", { style: "flex:none;" }, [caption(label), h(MockRail, props)]);

/** Focus today (every other row muted in red) beside the same moment marked the other way round. */
export const FocusTodayVsInverted: Story = {
  render: () => () => board([
    column("TODAY", { variant: "today", idle: true }),
    column("INVERTED", { variant: "inverted", idle: true }),
  ]),
};

/** A - picked rows move to a section on top. */
export const A_OnStageSection: Story = {
  render: () => () => board([column("A · ON STAGE", { variant: "stage", picked: ["limits"] })]),
};

/** B - rows stay in their projects; the lead slot picks. */
export const B_LitRows: Story = {
  render: () => () => board([column("B · LIT ROWS", { variant: "lit", picked: ["limits"] })]),
};

/** C - three seats; the mic takes one. */
export const C_Seats: Story = {
  render: () => () => board([column("C · SEATS", { variant: "seats", picked: ["limits"] })]),
};

/** A, B and C side by side, same moment. */
export const SideBySide: Story = {
  render: () => () => board([
    column("A · ON STAGE", { variant: "stage", picked: ["limits"] }),
    column("B · LIT ROWS", { variant: "lit", picked: ["limits"] }),
    column("C · SEATS", { variant: "seats", picked: ["limits"] }),
  ]),
};

/** B at the narrowest column. */
export const NarrowColumn: Story = {
  render: () => () => board([column("B · 220 PX", { variant: "lit", picked: ["limits"], width: 220 })]),
};

/** B with the picked row's project folded. */
export const FoldedProject: Story = {
  render: () => () => board([column("B · FOLDED", { variant: "lit", picked: ["limits"], folded: ["atlas-api"] })]),
};
