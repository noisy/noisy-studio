import type { Meta, StoryObj } from "@storybook/vue3";
import AgentTabs from "../components/AgentTabs.vue";
import Companion, { type CompanionAgent, type CompanionMessage } from "../components/Companion.vue";
import ConversationLog from "../components/ConversationLog.vue";
import ThemeScope from "../components/ThemeScope.vue";
import "../styles/companion-window.css";
import "../styles/dashboard.css";
import { BASE_IDS } from "../theme/bases";
import { PRESETS } from "../theme/presets";
import { SETTLED_AGENTS } from "./agentTabs.fixture";
import { FEED, LIST_ARGS } from "./themeShowcase.fixture";
import ThemeShowcase from "./ThemeShowcase.vue";

/** The built-in themes on real screens: the main window with its list,
 *  conversation and rail, the rail's popovers, the bubbles, the list and
 *  the widget, each in a ThemeScope - the way the app wears a theme on
 *  <html>. Each theme fixes its own meaning colours (waiting, mute,
 *  speaking, thinking): the accent never recolours them.
 *
 *  Any other story can wear a theme too, from the Theme toolbar or with
 *  `&globals=theme:daylight` in its URL. Promoted from Lab/ColorSchemes. */
const meta: Meta<typeof ThemeShowcase> = {
  title: "Dashboard/ThemeShowcase",
  component: ThemeShowcase,
  parameters: { layout: "fullscreen" },
  argTypes: {
    theme: { control: "select", options: [...BASE_IDS] },
    open: { control: "select", options: [null, "voices", "character", "text"] },
  },
};
export default meta;
type Story = StoryObj<typeof ThemeShowcase>;

const board = (theme: (typeof BASE_IDS)[number]): Story => ({ args: { theme } });

/** Graphite and pastels, the first look: your words on soft teal, the agent's on a quiet card. */
export const Classic = board("classic");
/** Classic's graphite, colours woken up: your words on aqua, the agent's name in pink. */
export const Lift = board("lift");
/** Warm charcoal; your words on cream paper, the agent on dark cards under a teal name. */
export const Hearth = board("hearth");
/** Deep water: the agent on aqua-lit cards, your words quiet under a pink name. */
export const Tide = board("tide");
/** Near-black, full chroma: your words on solid lime, the agent calm under a magenta name. */
export const Signal = board("signal");
/** Plum dusk, after Rosé Pine: dusty rose you, sea-foam agent. */
export const Velvet = board("velvet");
/** Arctic slate, after Nord: frost you, aurora-mauve agent on deep wells. */
export const Fjord = board("fjord");
/** An evening forest, after Everforest: sage teal you, blossom agent. */
export const Grove = board("grove");
/** Sumi ink, after Kanagawa: the agent on wave blue, you in parchment. */
export const Inkwell = board("inkwell");
/** Light mode: warm paper, your words on blue, the agent on white cards under a plum name. */
export const Daylight = board("daylight");
/** Light: crisp white, after GitHub's Primer: blue you, white agent cards. */
export const Porcelain = board("porcelain");
/** Light: rosy linen, after Rosé Pine Dawn: rose you, pine agent. */
export const Linen = board("linen");
/** Light: cream paper, after Flexoki: teal ink you, black ink agent. */
export const Vellum = board("vellum");

/** A popover open over the rail, or the text box, in the theme the Theme toolbar picks
 *  (or `&globals=theme:signal`). */
const popover = (open: "voices" | "character" | "text"): Story => ({
  render: (_args, { globals }) => ({
    components: { ThemeShowcase },
    setup: () => ({ theme: globals.theme ?? "classic", open }),
    template: `<ThemeShowcase :theme="theme" :open="open" />`,
  }),
});
/** The voice list open over the rail: it must cover Real-time and Audio
 *  settings, not slide under them. */
export const VoiceList = popover("voices");
/** The Character popover open over the rail. */
export const Character = popover("character");
/** The text box open under the conversation, with an unsent draft: a field
 *  sunk into the panel. */
export const TextBox = popover("text");

/** The bubbles alone, every theme in a row: your bubbles and the agent's
 *  should differ clearly in each. */
export const Bubbles: Story = {
  render: () => ({
    components: { ConversationLog, ThemeScope },
    setup: () => ({ presets: PRESETS, FEED }),
    template: `<div style="display:grid;grid-template-columns:repeat(${PRESETS.length}, 420px);width:max-content">
      <ThemeScope v-for="p in presets" :key="p.id" :theme="p.id" style="padding:16px 16px 24px">
        <h3 style="margin:0 0 12px;font:600 14px var(--sans)">{{ p.name }}</h3>
        <ConversationLog :utterances="FEED" :playing-id="4" />
      </ThemeScope>
    </div>`,
  }),
};

/** The conversation list, every theme in a row: amber waits, red is muted
 *  with unheard messages, green speaks, violet works. Settled is open, for
 *  the faint ended rows. */
export const ConversationList: Story = {
  render: () => ({
    components: { AgentTabs, ThemeScope },
    setup: () => ({ presets: PRESETS, LIST_ARGS, SETTLED_AGENTS }),
    template: `<div style="display:grid;grid-template-columns:repeat(${PRESETS.length}, 290px);width:max-content">
      <ThemeScope v-for="p in presets" :key="p.id" :theme="p.id" style="padding:16px 11px">
        <h3 style="margin:0 0 8px 8px;font:600 14px var(--sans)">{{ p.name }}</h3>
        <AgentTabs v-bind="LIST_ARGS" :settled-open="true" :settled-agents="SETTLED_AGENTS" />
      </ThemeScope>
    </div>`,
  }),
};

const WIDGET_FEED: CompanionMessage[] = [
  { id: 1, role: "claude", text: "I'm ready." },
  { id: 2, role: "user", text: "Show me the widget in every theme." },
  { id: 3, role: "claude", text: "Here it is, opaque above and see-through over a desktop below." },
];
const WIDGET_AGENTS: CompanionAgent[] = [
  { name: "stream-day-2", voice: "lux", active: true },
  { name: "chat", voice: "eve", waiting: 2 },
  { name: "talk-me-through", voice: "atlas" },
];

/** The widget in every theme: opaque, then transparent over a light and a
 *  dark desktop (the frame and bar show on hover; here, always). */
export const Widget: Story = {
  render: () => ({
    components: { Companion, ThemeScope },
    setup: () => ({ presets: PRESETS, feed: WIDGET_FEED, agents: WIDGET_AGENTS, desktops: ["#e8e4dc", "#23262d"] }),
    template: `<div style="display:grid;grid-template-columns:repeat(${PRESETS.length}, 400px);width:max-content">
      <ThemeScope v-for="p in presets" :key="p.id" :theme="p.id" style="padding:16px;display:grid;gap:12px">
        <h3 style="margin:0;font:600 14px var(--sans)">{{ p.name }}</h3>
        <Companion voice="lux" mode="claude" :feed="feed" :agents="agents" :max-height="200" draggable />
        <div v-for="bg in desktops" :key="bg" :style="{ background: bg, padding: '14px', borderRadius: '8px' }">
          <div class="companion-transparent"><div class="companion-window" style="height:240px">
            <div class="companion-host"><Companion voice="lux" mode="idle" :feed="feed" :agents="agents" :max-height="200" draggable /></div>
          </div></div>
        </div>
      </ThemeScope>
    </div>`,
  }),
};
