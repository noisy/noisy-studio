import type { Meta, StoryObj } from "@storybook/vue3";
import { reactive } from "vue";
import "../styles/dashboard.css";
import type { Character } from "../types";
import RealtimeToggle from "./RealtimeToggle.vue";
import VoicePersona from "./VoicePersona.vue";

const CHARACTER: Character = { voice: "lux", speed: 1, humor: 20, honesty: 60, verbosity: 40, talkative: 40 };

const meta: Meta<typeof VoicePersona> = {
  component: VoicePersona,
  title: "Dashboard/VoicePersona",
};
export default meta;
type Story = StoryObj<typeof VoicePersona>;

// Single states in a 300 px panel (narrow layout); the rail stories below show every width.
const PANEL = [() => ({ template: '<div style="width:300px;background:#04101a;padding:16px;"><story /></div>' })];

/** Idle portrait; Mute and Character beside it, the voice picker beneath. */
export const Idle: Story = {
  decorators: PANEL,
  args: { voice: "leo", speaking: false, character: { ...CHARACTER, voice: "leo" } },
};

/** The Speaking badge rides over the portrait while the agent speaks. */
export const Speaking: Story = {
  decorators: PANEL,
  args: { voice: "lux", speaking: true, character: CHARACTER },
};

/** A voice without a sprite falls back to the monogram hexagon. */
export const NoPortrait: Story = {
  decorators: PANEL,
  args: { voice: "mystery", speaking: false },
};

export const Saving: Story = {
  decorators: PANEL,
  args: { voice: "iris", pending: true, character: { ...CHARACTER, voice: "iris" } },
};
export const SaveFailed: Story = {
  decorators: PANEL,
  args: { voice: "leo", error: "Could not save character settings. Try again.", character: { ...CHARACTER, voice: "leo" } },
};

// The rail's three layouts (ConversationRail presets): minimal, compact (the
// default) and full. The block lays itself out by its own width: narrow
// below 300 px of its own, wide from there.
const RAIL_WIDTHS_PX = [200, 260, 340];
const RAIL_HEIGHT_PX = 560;

/** The top of the rail at each width, live: mute, change the voice, open
 * Character - both popups open under the whole block, over Real-time. */
export const AtRailWidths: Story = {
  render: () => ({
    components: { VoicePersona, RealtimeToggle },
    setup() {
      const rails = reactive(RAIL_WIDTHS_PX.map((width) => ({ width, voice: "lux", muted: false, character: { ...CHARACTER } })));
      return { rails, RAIL_HEIGHT_PX };
    },
    template: `<main class="hud" style="height:auto;flex-direction:row;align-items:flex-start;gap:28px;padding:20px">
      <figure v-for="rail in rails" :key="rail.width" style="margin:0">
        <figcaption style="margin-bottom:8px;font:12px var(--sans);color:var(--muted)">Rail {{ rail.width }} px</figcaption>
        <aside class="convo-rail" :style="{ width: rail.width + 'px', height: RAIL_HEIGHT_PX + 'px' }">
          <section class="railbox"><VoicePersona :voice="rail.voice" :muted="rail.muted" :character="rail.character"
            @toggle-mute="rail.muted = !rail.muted" @change="rail.voice = $event" @character-change="Object.assign(rail.character, $event)" /></section>
          <section class="railbox"><div class="railtitle">Real-time</div><RealtimeToggle :here="false" :disabled="false" /></section>
        </aside>
      </figure>
    </main>`,
  }),
};

// The states that stress the layout, one row each, at the three widths.
const STATES = [
  { name: "Speaking", props: { voice: "lux", speaking: true, character: CHARACTER } },
  { name: "Muted, long engine label", props: { voice: "lux", muted: true, character: CHARACTER, voiceLabels: { lux: "macOS system voice" } } },
  { name: "Longest voice name", props: { voice: "celeste", character: { ...CHARACTER, voice: "celeste" } } },
  { name: "No character yet", props: { voice: "leo" } },
  { name: "Saving", props: { voice: "iris", pending: true, character: { ...CHARACTER, voice: "iris" } } },
];

/** Every stressing state at every width: nothing wraps, spills or leaves a gap. */
export const StatesAtRailWidths: Story = {
  render: () => ({
    components: { VoicePersona },
    setup: () => ({ STATES, RAIL_WIDTHS_PX }),
    template: `<main class="hud" style="height:auto;display:grid;grid-template-columns:repeat(${RAIL_WIDTHS_PX.length}, max-content);gap:18px 28px;padding:20px">
      <template v-for="state in STATES" :key="state.name">
        <figure v-for="width in RAIL_WIDTHS_PX" :key="state.name + width" style="margin:0">
          <figcaption style="margin-bottom:6px;font:11px var(--sans);color:var(--muted)">{{ state.name }} · rail {{ width }} px</figcaption>
          <aside class="convo-rail" :style="{ width: width + 'px' }"><section class="railbox"><VoicePersona v-bind="state.props" /></section><section class="railbox" /></aside>
        </figure>
      </template>
    </main>`,
  }),
};
