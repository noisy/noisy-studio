import type { Meta, StoryObj } from "@storybook/vue3";
import { ref } from "vue";
import "../styles/dashboard.css";
import ConversationLog from "./ConversationLog.vue";
import ConversationRail from "./ConversationRail.vue";
import RailSettings from "./RailSettings.vue";
import RealtimeToggle from "./RealtimeToggle.vue";
import TurnHistory from "./TurnHistory.vue";
import VoicePersona from "./VoicePersona.vue";
import type { AudioChange, AudioControlId } from "./audioControls";
import { RAIL_WIDTH } from "../composables/useColumnWidth";
import type { Character, DaemonStatus, Utterance } from "../types";

const meta: Meta<typeof ConversationRail> = { component: ConversationRail, title: "Dashboard/ConversationRail", parameters: { layout: "fullscreen" } };
export default meta;

// The rail's three layouts: full, compact (the default) and minimal.
const PRESETS = [{ label: "Full", px: 340 }, { label: "Compact", px: RAIL_WIDTH.default }, { label: "Minimal", px: 200 }];
const STATUS = {
  detection_mode: "auto", end_silence_ms: 4000, input_device: "Jabra Link 380", language: "pl", mic_sensitivity: 50, smart_turn: 0,
  tts_mode: "batch", mode: "live", max_utterance_ms: 600000, realtime_idle_minutes: 10, realtime_delivery: "off",
} as unknown as DaemonStatus;
const DEVICES = [{ name: "Jabra Link 380", default: true }, { name: "MacBook Pro Microphone", default: false }];
const STATUS_KEYS: Partial<Record<AudioControlId, string>> = {
  microphone: "input_device", language: "language", turn: "detection_mode", agent: "tts_mode", recognition: "mode", length: "max_utterance_ms",
  silence: "end_silence_ms", liveSilence: "realtime_end_silence_ms", sensitivity: "mic_sensitivity", smart: "smart_turn", liveIdle: "realtime_idle_minutes", liveDelivery: "realtime_delivery",
};
const now = Date.now() / 1000;
const row = (id: number, role: "user" | "claude", text: string) => ({
  id, role, text, status: role === "user" ? "delivered to Claude" : "played", detail: "", cost_usd: 0, agent: "mri",
  started_at: now - 600 + id * 50, updated_at: now - 600 + id * 50, committed_at: now - 600 + id * 50, voice: "lux",
}) as Utterance;
const FEED: Utterance[] = [
  row(1, "user", "Jak idą testy modułu real-time?"),
  row(2, "claude", "836 testów przechodzi, jeden pominięty."),
  row(3, "user", "Dobra, to teraz prawy panel."),
  row(4, "claude", "Głos na górze, potem real-time, ustawienia, a historia tur na samym dole."),
];

/** The conversation beside its rail, live: drag the rail's left edge (or focus it and use the
 * arrows), or jump to a layout below; mute, change the voice, start real-time, choose settings. */
export const Live: StoryObj<typeof ConversationRail> = {
  render: () => ({
    components: { ConversationLog, ConversationRail, RailSettings, RealtimeToggle, TurnHistory, VoicePersona },
    setup() {
      const remount = ref(0);
      function pick(px: number) {
        try { localStorage.setItem(RAIL_WIDTH.storageKey, String(px)); } catch { /* storage blocked */ }
        remount.value += 1;
      }
      const status = ref(STATUS);
      const cues = ref(true);
      function change({ id, value }: AudioChange) {
        if (id === "cues") { cues.value = value === "on"; return; }
        const key = STATUS_KEYS[id];
        if (key) status.value = { ...status.value, [key]: /^\d+(\.\d+)?$/.test(value) ? Number(value) : value } as DaemonStatus;
      }
      const persona = ref({ voice: "lux", muted: false, character: { voice: "lux", speed: 1, humor: 20, honesty: 60, verbosity: 40, talkative: 40 } as Character });
      const live = ref(false);
      const meter = { contextTokens: 23_400, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 };
      return { remount, pick, PRESETS, status, cues, change, DEVICES, persona, live, meter, FEED };
    },
    template: `<main class="hud" style="height:820px;padding:20px">
      <div class="convo-body">
        <div class="convo-main"><ConversationLog :utterances="FEED" /></div>
        <ConversationRail :key="remount">
          <section class="railbox"><VoicePersona :voice="persona.voice" :muted="persona.muted" :character="persona.character"
            @toggle-mute="persona.muted = !persona.muted" @change="persona.voice = $event" @character-change="Object.assign(persona.character, $event)" /></section>
          <section class="railbox"><div class="railtitle">Real-time</div>
            <RealtimeToggle :here="live" :meter="live ? meter : null" :disabled="false" @start="live = true" @stop="live = false" /></section>
          <RailSettings :status="status" :devices="DEVICES" :cues-enabled="cues" @change="change" />
          <section class="railbox rail-history"><div class="railtitle">Turn history</div><TurnHistory :utterances="FEED" /></section>
        </ConversationRail>
      </div>
      <p style="display:flex;gap:6px;align-items:center;margin:0;font-size:12px;color:var(--muted)">Jump to
        <button v-for="p in PRESETS" :key="p.label" type="button" class="ctl" @click="pick(p.px)">{{ p.label }} · {{ p.px }} px</button>
      </p>
    </main>`,
  }),
};
