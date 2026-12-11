import type { Meta, StoryObj } from "@storybook/vue3";
import { ref } from "vue";
import "../styles/dashboard.css";
import RailSettings from "./RailSettings.vue";
import { AUDIO_CONTROL_IDS, type AudioChange, type AudioControlId } from "./audioControls";
import { DEFAULT_RAIL_CONTROLS } from "../composables/useRailControls";
import type { DaemonStatus } from "../types";

const meta: Meta<typeof RailSettings> = { component: RailSettings, title: "Dashboard/RailSettings" };
export default meta;
type Story = StoryObj<typeof RailSettings>;

const STATUS = {
  detection_mode: "auto", end_silence_ms: 4000, input_device: "Jabra Link 380", language: "pl", mic_sensitivity: 50, smart_turn: 0,
  tts_mode: "batch", mode: "live", max_utterance_ms: 600000, realtime_idle_minutes: 10, realtime_delivery: "off",
} as unknown as DaemonStatus;
const DEVICES = [{ name: "Jabra Link 380", default: true }, { name: "MacBook Pro Microphone", default: false }, { name: "Elgato Wave:3 USB Condenser Microphone (Cam Link)", default: false }];
// Which status field each control changes, so the story answers like the daemon.
const STATUS_KEYS: Partial<Record<AudioControlId, string>> = {
  microphone: "input_device", language: "language", turn: "detection_mode", agent: "tts_mode", speed: "default_speed", recognition: "mode", length: "max_utterance_ms",
  silence: "end_silence_ms", liveSilence: "realtime_end_silence_ms", sensitivity: "mic_sensitivity", smart: "smart_turn", liveIdle: "realtime_idle_minutes", liveDelivery: "realtime_delivery",
};

/** The rail at the given widths, each with the given controls chosen; changes apply like the daemon's. */
function rails(widths: number[], chosen: readonly AudioControlId[], status: Partial<DaemonStatus> = {}): Story["render"] {
  return () => ({
    components: { RailSettings },
    setup() {
      try { localStorage.setItem("noisy.layout.railControls", JSON.stringify(chosen)); } catch { /* storage blocked: the default */ }
      const current = ref({ ...STATUS, ...status } as DaemonStatus);
      const cues = ref(true);
      function change({ id, value }: AudioChange) {
        if (id === "cues") { cues.value = value === "on"; return; }
        const key = STATUS_KEYS[id];
        if (key) current.value = { ...current.value, [key]: /^\d+(\.\d+)?$/.test(value) ? Number(value) : value } as DaemonStatus;
      }
      return { widths, current, cues, change, DEVICES };
    },
    template: `<main class="hud" style="height:auto;flex-direction:row;align-items:flex-start;gap:28px;padding:20px">
      <figure v-for="width in widths" :key="width" style="margin:0">
        <figcaption style="margin-bottom:8px;font:12px var(--sans);color:var(--muted)">Rail {{ width }} px</figcaption>
        <aside class="convo-rail" :style="{ width: width + 'px' }"><RailSettings :status="current" :devices="DEVICES" :cues-enabled="cues" @change="change" /></aside>
      </figure>
    </main>`,
  });
}

/** The default three at the rail's three layouts: full, compact (the default 260 px) and
 * minimal, where the section folds to its title - click the title to open it. */
export const AtRailWidths: Story = { render: rails([340, 260, 200], DEFAULT_RAIL_CONTROLS) };

/** Every control chosen, the longest labels and microphone name: nothing spills at any width. */
export const EveryControl: Story = { render: rails([340, 260, 200], AUDIO_CONTROL_IDS, { input_device: "Elgato Wave:3 USB Condenser Microphone (Cam Link)" }) };

/** Every control at the rail's tightest widths, opened (the minimal rail folds): 180, the
 * narrowest, where the title reads "Audio"; 197, the narrowest with "Audio settings" beside
 * Adjust and the cog; 219, the widest minimal one; 220, the narrowest compact one, where
 * "Push to talk" takes its full width beside a narrower "Auto"; 252, where the two are equal
 * again. Push to talk and At pauses are on, so the longest options are the lit ones and End
 * silence shows its notice. */
export const EveryControlAtTheEdges: Story = {
  render: rails([180, 197, 219, 220, 252], AUDIO_CONTROL_IDS, { detection_mode: "ptt", realtime_delivery: "pauses" } as Partial<DaemonStatus>),
  play: ({ canvasElement }) => canvasElement.querySelectorAll<HTMLButtonElement>(".fold").forEach((fold) => fold.click()),
};

/** Push to talk: End silence says when it applies, Smart turn is used in Auto mode only,
 * and streaming that the engine cannot do is unavailable. */
export const PushToTalk: Story = {
  render: rails([260], ["turn", "silence", "smart", "agent"], { detection_mode: "ptt", speech_live_available: false } as Partial<DaemonStatus>),
};

/** Nothing chosen: the rail says where the controls are. */
export const NothingChosen: Story = { render: rails([260], []) };
