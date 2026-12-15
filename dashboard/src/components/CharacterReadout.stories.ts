import type { Meta, StoryObj } from "@storybook/vue3";
import { onBeforeUnmount, onMounted, ref } from "vue";
import type { Character } from "../types";
import CharacterReadout from "./CharacterReadout.vue";
import HudPanel from "./HudPanel.vue";
import StatusStrip from "./StatusStrip.vue";

const meta: Meta = { title: "Dashboard/CharacterReadout" };
export default meta;

const character = { humor: 60, honesty: 80, verbosity: 60, talkative: 100, voice: "altair", speed: 1.15 };
const SNAPSHOT_MS = 300; // the daemon pushes at least once a second, often faster

// The editor on its own.
export const Content: StoryObj = {
  render: () => ({
    components: { CharacterReadout },
    setup: () => {
      const current = ref(character);
      return { current, edit: (patch: Partial<Character>) => { current.value = { ...current.value, ...patch }; } };
    },
    template: `<div style="max-width:330px"><CharacterReadout :character="current" @change="edit" /></div>`,
  }),
};

/** As in the app: the daemon hands down a new character object with the same
 * values several times a second, and a saved change comes back in it. A held
 * slider must stay under the hand, also with the pointer far off the slider,
 * and Speed alike; "Saved" lists what each release sent. */
export const WhileTheDaemonPolls: StoryObj = {
  render: () => ({
    components: { CharacterReadout },
    setup() {
      const live = ref<Character>({ ...character });
      const saved = ref<Partial<Character>[]>([]);
      let snapshots: ReturnType<typeof setInterval> | undefined;
      onMounted(() => { snapshots = setInterval(() => { live.value = { ...live.value }; }, SNAPSHOT_MS); });
      onBeforeUnmount(() => clearInterval(snapshots));
      function save(patch: Partial<Character>) {
        saved.value = [...saved.value, patch];
        live.value = { ...live.value, ...patch };
      }
      return { live, saved, save };
    },
    template: `<div style="max-width:330px">
      <CharacterReadout :character="live" @change="save" />
      <p class="saved" style="font:11px var(--mono);color:var(--muted)">Saved: {{ saved.map((p) => JSON.stringify(p)).join(" ") || "nothing yet" }}</p>
    </div>`,
  }),
};

/** The stored values and displayed scales have the same direction (#108). */
export const VerbosityRange: StoryObj = {
  render: () => ({
    components: { CharacterReadout },
    setup: () => ({
      quiet: { ...character, verbosity: 0, talkative: 0 },
      expansive: { ...character, verbosity: 100, talkative: 100 },
    }),
    template: `<div style="display:flex;gap:48px">
      <div style="width:280px"><h3>Radio clicks, only when asked</h3><CharacterReadout :character="quiet" /></div>
      <div style="width:280px"><h3>Lecture, frequent updates</h3><CharacterReadout :character="expansive" /></div>
    </div>`,
  }),
};

// As it actually sits on the dashboard — inside a titled HudPanel.
export const InPanel: StoryObj = {
  render: () => ({
    components: { CharacterReadout, HudPanel },
    setup: () => ({ character }),
    template: `
      <div style="max-width:330px">
        <HudPanel index="04" title="CHARACTER SETTINGS">
          <CharacterReadout :character="character" />
        </HudPanel>
      </div>`,
  }),
};

// Inside the persona rail, which recolors --cyan → --violet. Regression
// guard: humor must stay BLUE here (it used to turn violet). If humor and
// talkative look identical, the fix regressed.
export const InPersonaRail: StoryObj = {
  name: "in persona rail (--cyan → --violet)",
  render: () => ({
    components: { CharacterReadout },
    setup: () => ({ character }),
    template: `
      <div style="max-width:330px; --cyan: var(--violet); --cyan-hi: var(--violet-hi); --cyan-dim: var(--violet-dim); --glow-cyan: var(--glow-violet); background: color-mix(in srgb, var(--violet) 6%, transparent); padding:14px">
        <CharacterReadout :character="character" />
      </div>`,
  }),
};

// StatusStrip lives here too (it shares the readout look); kept as a story.
export const Status: StoryObj = {
  render: () => ({
    components: { StatusStrip },
    setup: () => ({
      status: {
        turn: { state: "handover", playback_active: true, owner: "a1" }, ptt_held: true,
        listening: false, muted: false, recording: false, claude_speaking: true,
        speaking_agents: [], queued: 1, session_cost_usd: { user: 0.0021, claude: 0.0226 },
        credits_usd: 4.53, mode: "live", tts_mode: "live", end_silence_ms: 800, mic_sensitivity: 50,
        smart_turn: 0, smart_turn_mode: "soft", language: "pl", agents: {},
        agent_labels: {}, active_agent: null,
      },
    }),
    template: `<div style="max-width:330px"><StatusStrip :status="status" :offline="false" /></div>`,
  }),
};

/** The native echo tail: the clip has ended, but the daemon keeps the mic
 * paused a moment longer so it does not hear the speakers' last ring. The
 * legacy fields still say an agent speaks; the turn says nobody does, and
 * the strip reads IDLE, not SPEAKING (#214). */
export const EchoTail: StoryObj = {
  render: () => ({
    components: { StatusStrip },
    setup: () => ({
      status: {
        turn: { state: "idle", playback_active: false, owner: null }, ptt_held: false,
        listening: false, muted: false, recording: false, claude_speaking: true,
        speaking_agents: ["a1"], playing_utterance_id: 0, queued: 0,
        session_cost_usd: { user: 0.0021, claude: 0.0226 },
        credits_usd: 4.53, mode: "live", tts_mode: "live", end_silence_ms: 800, mic_sensitivity: 50,
        smart_turn: 0, smart_turn_mode: "soft", language: "pl", agents: {},
        agent_labels: {}, active_agent: null,
      },
    }),
    template: `<div style="max-width:330px"><StatusStrip :status="status" :offline="false" /></div>`,
  }),
};

export const RealtimeMic: StoryObj = {
  render: () => ({
    components: { StatusStrip },
    setup: () => ({ status: { turn: { state: "idle", owner: null, playback_active: false },
      detection_mode: "ptt", realtime_agent: "a1", listening: true } }),
    template: '<StatusStrip :status="status" :offline="false" />',
  }),
};
