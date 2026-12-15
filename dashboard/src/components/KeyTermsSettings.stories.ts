import type { Meta, StoryObj } from "@storybook/vue3";
import "../styles/dashboard.css";
import { resetScenario } from "../storybook/daemon.fixture";
import KeyTermsSettings from "./KeyTermsSettings.vue";

const meta: Meta<typeof KeyTermsSettings> = { component: KeyTermsSettings, title: "Dashboard/KeyTermsSettings" };
export default meta;

/** Settings › Audio, under the audio controls: the daemon's saved terms ("merge request",
 * "Kubernetes" in the fixture). Edit and Save; a line over 50 characters or a repeat is named. */
export const InSettings: StoryObj<typeof KeyTermsSettings> = {
  render: () => ({ components: { KeyTermsSettings }, template: `<main class="hud" style="height:auto;padding:20px;max-width:720px"><KeyTermsSettings /></main>` }),
};

export const Pending = { ...InSettings, beforeEach: () => resetScenario("settings-pending") };
export const Refused = { ...InSettings, beforeEach: () => resetScenario("settings-failed") };
