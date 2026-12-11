import type { Meta, StoryObj } from "@storybook/vue3";
import "../styles/dashboard.css";
import ShowWidgetButton from "./ShowWidgetButton.vue";

const meta: Meta<typeof ShowWidgetButton> = { component: ShowWidgetButton, title: "Dashboard/ShowWidgetButton" };
export default meta;

/** In the desktop app's footer, at the right edge before the version. A stand-in plays the
 * shell; in a plain browser the button is absent (there is no widget to bring up). */
export const InTheApp: StoryObj<typeof ShowWidgetButton> = {
  render: () => {
    (window as unknown as { noisyShell?: object }).noisyShell = { showWidget: () => console.info("show widget") };
    return {
      components: { ShowWidgetButton },
      template: `<main class="hud" style="height:auto;padding:20px"><footer><span>Queue <b>0</b></span><ShowWidgetButton style="margin-left:auto" /><span>Ready</span></footer></main>`,
    };
  },
};
