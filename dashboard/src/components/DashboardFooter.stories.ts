import type { Meta, StoryObj } from "@storybook/vue3";
import "../styles/dashboard.css";
import { PROBLEMS } from "../attention";
import type { DaemonStatus } from "../types";
import DashboardFooter from "./DashboardFooter.vue";

const meta: Meta<typeof DashboardFooter> = {
  component: DashboardFooter,
  title: "Dashboard/DashboardFooter",
  parameters: { layout: "fullscreen" },
  decorators: [() => ({
    // The desktop app's shell, so "Show widget" holds its place too.
    setup() { (window as unknown as { noisyShell?: object }).noisyShell = { showWidget: () => console.info("show widget") }; },
    template: '<main class="hud" style="height:auto;padding:20px"><story /></main>',
  })],
};
export default meta;
type Story = StoryObj<typeof DashboardFooter>;

const status = (attention: string[] = []) => ({
  recognition_mode: "live", mode: "live", language: "", queued: 0, version: "3.0.0-beta.3", attention,
}) as unknown as DaemonStatus;

export const Ready: Story = { args: { status: status(), offline: false } };

/** Everything that can take the place of "Ready", with what to do about it.
 * Between the rows only the middle and the corner may change. */
export const EveryProblem: Story = {
  render: () => ({
    components: { DashboardFooter },
    setup: () => ({ rows: [[], ...Object.keys(PROBLEMS).map((code) => [code])].map(status) }),
    template: '<DashboardFooter v-for="(row, i) in rows" :key="i" :status="row" :offline="false" />',
  }),
};

/** Two at once: the first is shown, "1 of 2 ›" goes to the next. */
export const TwoProblems: Story = {
  args: { status: status(["input_monitoring_missing", "accessibility_missing"]), offline: false },
};

/** A last status is no news about a service that is gone. */
export const Offline: Story = { args: { status: status(["no_microphone"]), offline: true } };

/** Narrow windows cut the sentence (the tooltip has it all) or wrap the line. */
export const Narrow: Story = {
  render: () => ({
    components: { DashboardFooter },
    setup: () => ({ widths: [1000, 820, 560], row: status(["microphone_stuck", "settings_unsaved"]) }),
    template: '<div v-for="width in widths" :key="width" :style="{ width: `${width}px` }"><DashboardFooter :status="row" :offline="false" /></div>',
  }),
};
