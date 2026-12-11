import type { Meta, StoryObj } from "@storybook/vue3";
import AgentTabs from "../../components/AgentTabs.vue";
import ConversationLog from "../../components/ConversationLog.vue";
import "../../styles/dashboard.css";
import { SETTLED_AGENTS } from "../../storybook/agentTabs.fixture";
import { FEED, LIST_ARGS } from "./fixtures";
import SchemeApp from "./SchemeApp.vue";
import SchemeCard from "./SchemeCard.vue";
import SchemeFrame from "./SchemeFrame.vue";
import SchemeMark from "./SchemeMark.vue";
import { SCHEMES, type SchemeId } from "./schemes";

/** Colour schemes for the whole app, five proposals beside today's
 *  (2026-12-11). Krzysztof: "it looks serious, but sad". Layout and design
 *  stay; only the tokens change, scoped to a wrapper like [data-accent].
 *  Every scheme fixes its own meaning colours (waiting, mute, speaking,
 *  thinking) - the accent never recolours them - and separates your bubbles
 *  from the agent's far more than today. See README.md beside this file.
 *  The Accent toolbar has no effect here: each scheme sets its own. */
const meta: Meta<typeof SchemeApp> = {
  title: "Lab/ColorSchemes",
  component: SchemeApp,
  parameters: { layout: "fullscreen" },
};
export default meta;
type Story = StoryObj<typeof SchemeApp>;

/** All five beside today's, at a glance: the mood, the marks, the list's
 *  signals and one bubble from each side. */
export const Overview: Story = {
  render: () => ({
    components: { SchemeCard },
    setup: () => ({ ids: SCHEMES.map((s) => s.id) }),
    template: `<div style="display:grid;grid-template-columns:repeat(3, 640px);gap:20px;padding:20px;background:#0e0f11;width:max-content">
      <SchemeCard v-for="id in ids" :key="id" :scheme="id" />
    </div>`,
  }),
};

const app = (scheme: SchemeId): Story => ({ args: { scheme } });

/** Main as of 11 Dec, drawn the same way: the reference. */
export const Today = app("today");
/** Today's graphite, the colours woken up: aqua you, pink agent. */
export const Lift = app("lift");
/** Warm charcoal and cream; your words on paper, the agent on dark cards. */
export const Hearth = app("hearth");
/** Deep blue-teal instead of grey: pink you, aqua agent. */
export const Tide = app("tide");
/** The bold one: near-black, full chroma, solid lime bubbles. */
export const Signal = app("signal");
/** Light mode: warm paper, white panels, blue you, plum agent. */
export const Daylight = app("daylight");

/** The bubbles alone, every scheme in a row: the difference between your
 *  bubbles and the agent's is the main complaint about today. */
export const Bubbles: Story = {
  render: () => ({
    components: { ConversationLog, SchemeFrame },
    setup: () => ({ schemes: SCHEMES, FEED }),
    template: `<div style="display:grid;grid-template-columns:repeat(6, 420px);width:max-content">
      <SchemeFrame v-for="s in schemes" :key="s.id" :scheme="s.id" style="padding:16px 16px 24px">
        <h3 style="margin:0 0 12px;font:600 14px var(--sans)">{{ s.name }}</h3>
        <ConversationLog :utterances="FEED" :playing-id="4" />
      </SchemeFrame>
    </div>`,
  }),
};

/** The conversation list, every scheme in a row: amber waits (counts,
 *  minutes, the project's sum), red is muted with unheard messages, green
 *  speaks, violet works. None of them moves when the accent changes.
 *  Settled is open, for the faint ended rows. */
export const ConversationList: Story = {
  render: () => ({
    components: { AgentTabs, SchemeFrame },
    setup: () => ({ schemes: SCHEMES, LIST_ARGS, SETTLED_AGENTS }),
    template: `<div style="display:grid;grid-template-columns:repeat(6, 290px);width:max-content">
      <SchemeFrame v-for="s in schemes" :key="s.id" :scheme="s.id" style="padding:16px 11px">
        <h3 style="margin:0 0 8px 8px;font:600 14px var(--sans)">{{ s.name }}</h3>
        <AgentTabs v-bind="LIST_ARGS" :settled-open="true" :settled-agents="SETTLED_AGENTS" />
      </SchemeFrame>
    </div>`,
  }),
};

/** The mark recoloured per scheme: the app icon and the dev build's, at
 *  Dock, Finder and menu-bar sizes, on a dark and a light desktop. The
 *  geometry is desktop/build/icon.svg's; the dev build keeps a yellow mark. */
export const Logo: Story = {
  render: () => ({
    components: { SchemeMark },
    setup: () => ({ schemes: SCHEMES, desktops: ["#1d1e22", "#ecebe8"] }),
    template: `<div style="display:grid;gap:0;width:max-content;font:12px var(--sans)">
      <div v-for="bg in desktops" :key="bg" :style="{ background: bg, padding: '24px', display: 'flex', gap: '36px' }">
        <figure v-for="s in schemes" :key="s.id" style="margin:0;display:grid;gap:10px;justify-items:start">
          <div v-for="kind in ['app', 'dev']" :key="kind" style="display:flex;align-items:flex-end;gap:10px">
            <SchemeMark :colors="s.mark[kind]" :size="96" />
            <SchemeMark :colors="s.mark[kind]" :size="32" />
            <SchemeMark :colors="s.mark[kind]" :size="16" />
          </div>
          <figcaption :style="{ color: bg === '#ecebe8' ? '#3a3631' : '#b4b8c0' }">{{ s.name }} · app, dev</figcaption>
        </figure>
      </div>
    </div>`,
  }),
};
