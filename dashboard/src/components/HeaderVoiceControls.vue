<script setup lang="ts">
// Header controls for sound in both directions (option C, picked
// 2026-11-27): YOU · INPUT holds the live mic meter and ONE mic slot,
// AGENTS · OUTPUT holds mute-all. The frames say which way sound goes, so
// two red mutes side by side cannot be confused.
//
// The mic slot's job follows the turn mode: Auto -> Mute mic; Push to talk
// -> Hold to talk (muting means nothing there: nothing is captured unless
// you hold). A mute left over from Auto shows in the same slot as "Mic
// muted" and a click unmutes, so it is never a dead end.
//
// A real-time session (2026-12-09) takes the mic through its own
// stream: the slot reads "⚡ Real-time" in cyan - a mode, not a mute - and
// the meter keeps moving, because the mic is still heard. A click mutes the
// mic for the session too.
//
// A mute or unmute waiting for the daemon reads "Muting…" / "Unmuting…" in
// amber (waiting), never the red of a mute: the mic may still hear you until
// the daemon confirms. The meter keeps showing what the daemon reports.
//
// AGENTS · OUTPUT also picks who you hear (2026-12-04): ADHD - every
// conversation speaks; Focus - only the one you talk to, the others wait as
// unheard and switching conversations hands the voice over.
import { chordLabel } from "./tabDetails";
import { computed } from "vue";
import Oscilloscope from "./Oscilloscope.vue";
import type { DaemonStatus, ListeningMode } from "../types";

// An absent boolean prop would read as false (an unmute request): default to none.
const props = withDefaults(defineProps<{
  status: DaemonStatus | null; offline: boolean; level: number;
  /** The mic mute state requested and not yet confirmed (null: none). */
  micPending?: boolean | null;
}>(), { micPending: null });
const emit = defineEmits<{ toggleMute: []; toggleAgentsMute: []; pttStart: []; pttStop: []; listeningMode: [mode: ListeningMode] }>();

// Geometry knobs. Each button keeps one width in every state, so a mode or
// mute change never moves its neighbours (the fixed-slot rule).
const METER_PX = 84;
const MIC_SLOT_PX = 172;
const AGENTS_SLOT_PX = 148;
const MODE_SEGMENT_PX = 62;

const LISTENING_MODES: { mode: ListeningMode; label: string; hint: string }[] = [
  { mode: "focus", label: "Focus", hint: "Hear only the conversation you talk to - the others wait as unheard" },
  { mode: "adhd", label: "ADHD", hint: "Hear every conversation" },
];

type MicSlot = "offline" | "muted" | "live" | "mute" | "talk" | "held" | "muting" | "unmuting";
const ptt = computed(() => props.status?.detection_mode === "ptt");
const slot = computed<MicSlot>(() => {
  const requested = props.micPending;
  if (props.status && requested !== null && requested !== !!props.status.muted) return requested ? "muting" : "unmuting";
  if (!props.status || (props.offline && ptt.value && !props.status.muted && !props.status.realtime_agent)) return "offline";
  if (props.status?.muted) return "muted";
  if (props.status?.realtime_agent) return "live";
  if (!ptt.value) return "mute";
  return props.status?.ptt_held ? "held" : "talk";
});
const toggleKey = computed(() => props.status?.ptt_toggle_key?.toUpperCase() ?? "");
// The global talk hotkey drawn on the button itself (toggle, else hold), so
// the key and the button read as one control. Same key-cap as the list rows.
const talkKey = computed(() => {
  const chords = { ...(props.status?.hotkeys?.stored ?? {}), ...(props.status?.hotkeys?.bindings ?? {}) };
  return chordLabel(chords.toggle || chords.hold || props.status?.ptt_toggle_key);
});
const micLabel = computed(() => ({ offline: "Mic offline", muted: "Mic muted", live: "⚡ Real-time", mute: "Mute mic", talk: "Hold to talk", held: "◉ On air", muting: "Muting…", unmuting: "Unmuting…" })[slot.value]);
const micHint = computed(() => ({
  offline: "Waiting for the voice service",
  muted: "Microphone muted - click to unmute",
  live: "Real-time has the microphone (a fast voice model fronts the conversation) - click to mute it",
  mute: "Listening - click to pause",
  talk: "Hold here, or hold Space",
  held: toggleKey.value ? `Live - ${toggleKey.value} or tap here to end` : "Release to send",
  muting: `Not muted yet - ${props.offline ? "queued until the voice service is back" : "waiting for the voice service"}. Click to stay live`,
  unmuting: `Still muted - ${props.offline ? "queued until the voice service is back" : "waiting for the voice service"}. Click to stay muted`,
})[slot.value]);
const agentsMuted = computed(() => !!props.status?.voice_muted);
const listeningMode = computed<ListeningMode>(() => props.status?.listening_mode ?? "adhd");
function pickListeningMode(mode: ListeningMode) {
  if (mode !== listeningMode.value) emit("listeningMode", mode);
}
const meterLevel = computed(() => (props.offline || props.status?.muted ? 0 : props.level));

// One button, two behaviours: a click toggles the mute; in push to talk a
// press holds the mic open until release (pointer capture keeps it held
// even when the pointer slides off).
const holds = computed(() => slot.value === "talk" || slot.value === "held");
function onClick() {
  if (!holds.value) emit("toggleMute");
}
function onPointerDown(event: PointerEvent) {
  if (!holds.value) return;
  (event.currentTarget as HTMLElement).setPointerCapture?.(event.pointerId);
  emit("pttStart");
}
// Release ALWAYS ends a hold, even if the slot changed under the finger
// (mic muted, mode switched): a swallowed release would leave the mic open
// while the parent keeps renewing the hold. Stopping is idempotent.
function onPointerUp() {
  emit("pttStop");
}
</script>

<template>
  <div class="voice" :style="{ '--meter': METER_PX + 'px', '--mic-slot': MIC_SLOT_PX + 'px', '--agents-slot': AGENTS_SLOT_PX + 'px', '--mode-segment': MODE_SEGMENT_PX + 'px' }">
    <fieldset class="group">
      <legend>You · input</legend>
      <span class="meter" aria-hidden="true"><Oscilloscope :level="meterLevel" /></span>
      <button
        type="button"
        class="slot mic"
        :class="slot"
        :disabled="slot === 'offline'"
        :aria-pressed="slot === 'muted' || slot === 'unmuting' || slot === 'held'"
        :title="micHint"
        @click="onClick"
        @pointerdown="onPointerDown"
        @pointerup="onPointerUp"
        @pointercancel="onPointerUp"
      ><span class="slot-label">{{ micLabel }}</span><kbd v-if="talkKey" class="keycap" :title="`Global hotkey: ${talkKey}`">{{ talkKey }}</kbd></button>
    </fieldset>
    <fieldset class="group">
      <legend>Agents · output</legend>
      <span class="modes" role="group" aria-label="Who you hear">
        <button
          v-for="option in LISTENING_MODES"
          :key="option.mode"
          type="button"
          class="mode"
          :class="{ on: option.mode === listeningMode }"
          :disabled="!status"
          :aria-pressed="option.mode === listeningMode"
          :title="option.hint"
          @click="pickListeningMode(option.mode)"
        >{{ option.label }}</button>
      </span>
      <button
        type="button"
        class="slot agents"
        :class="{ muted: agentsMuted }"
        :disabled="!status"
        :aria-pressed="agentsMuted"
        :title="agentsMuted ? 'Agents muted - click to resume playback' : 'Mute playback and keep replies for later'"
        @click="emit('toggleAgentsMute')"
      ><span class="slot-label">{{ agentsMuted ? "Agents muted" : "Mute all agents" }}</span></button>
    </fieldset>
  </div>
</template>

<style scoped>
.voice { display:flex; align-items:center; gap:8px; }
.group { display:flex; align-items:center; gap:6px; margin:0; padding:2px 6px 6px; border:1px solid var(--line); border-radius:10px; min-width:0; }
legend { padding:0 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.meter { width:var(--meter); height:30px; flex:none; }
.meter :deep(canvas) { height:100%; min-height:0; }
.slot { height:40px; padding:0 12px; font:500 13px var(--sans); color:var(--ink); background:var(--surface-hover); border:1px solid var(--line-strong); white-space:nowrap; }
.slot:hover:not(:disabled) { border-color:var(--cyan); }
.mic { width:var(--mic-slot); }
.mic .keycap { flex:none; margin-left:6px; height:16px; padding:0 4px; box-sizing:border-box; font:9px/14px var(--mono, monospace); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-bottom-width:2px; border-radius:4px; }
.agents { width:var(--agents-slot); }
/* Who you hear: a two-segment switch. The picked side is lit in cyan, the
   UI's neutral - red stays for muting; Focus mutes nobody, the others wait. */
.modes { display:flex; flex:none; }
.mode { width:var(--mode-segment); height:40px; padding:0; font:600 13px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:0; }
.mode:first-child { border-radius:7px 0 0 7px; }
.mode:last-child { border-radius:0 7px 7px 0; margin-left:-1px; }
.mode.on { position:relative; color:var(--ink); background:var(--surface-hover); border-color:var(--cyan); }
.mode:hover:not(:disabled):not(.on) { color:var(--ink); }
.slot-label { font-weight:600; }
/* Red = muting, amber = on air: the dashboard's colour meanings. Only the
   label pulses, on the shared mute cadence. */
.muted { color:var(--red); border-color:var(--red); }
.muted .slot-label { animation:mute-blink 1.6s step-end infinite; }
.held { color:var(--amber); border-color:var(--amber); }
/* Requested, not confirmed: amber means waiting. Never red before the daemon agrees. */
.muting, .unmuting { color:var(--waiting); border-color:var(--waiting); }
/* Live session = a picked mode, lit like the Focus | ADHD switch: cyan, never red. */
.live { color:var(--cyan); border-color:var(--cyan); }
.talk, .held { touch-action:none; user-select:none; }
@keyframes mute-blink { 50% { opacity:.55; } }
@media (max-width:760px) { .meter { display:none; } }
/* Phone width: the groups share the row and the buttons fill them. Widths
   still never depend on state, so nothing moves on a mute. */
@media (max-width:600px) { .voice { flex:1 1 100%; } .group { flex:1; } .slot { width:100%; } }
</style>
