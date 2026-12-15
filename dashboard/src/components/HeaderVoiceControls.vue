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
// AGENTS · OUTPUT also picks who you hear (2026-12-04; Pinned 2026-12-15):
// Focus - only the conversation the mic is on, the others wait as unheard
// and switching conversations hands the voice over; Pinned - the pinned
// conversations and the mic's; ADHD - every conversation but the hand-muted.
//
// The pinned conversations live INSIDE the middle segment (Lab/WhoYouHear,
// E1), never right of ADHD: a badge each (✕ unpins), "+" (a picker of the
// rest), and a dashed badge for the mic's conversation when it is not pinned
// - heard via the mic, not pinned. In Focus and ADHD only the pins stay,
// dimmed and inert (kept, not heard); "+" and the dashed badge belong to
// Pinned mode. With nothing to show the segment is a plain one, as wide as
// Focus and ADHD, so a header without pins costs one segment and no more.
//
// The middle segment is as wide as its content (the owner's choice, an
// explicit exception to the fixed-slot rule): its width is computed from the
// geometry below and animated, so Focus and ADHD keep their size and ADHD
// slides instead of jumping.
import { chordLabel, projectHue } from "./tabDetails";
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import Oscilloscope from "./Oscilloscope.vue";
import { heardViaMicOnly, pinBadges, pinCandidates, pinFace, pinnedAgents } from "../pinned";
import type { DaemonStatus, ListeningMode } from "../types";

// An absent boolean prop would read as false (an unmute request): default to none.
const props = withDefaults(defineProps<{
  status: DaemonStatus | null; offline: boolean; level: number;
  /** The mic mute state requested and not yet confirmed (null: none). */
  micPending?: boolean | null;
  /** How many pinned badges fit before "+N"; omit to follow the window. */
  badgeSlots?: number;
}>(), { micPending: null, badgeSlots: undefined });
const emit = defineEmits<{ toggleMute: []; toggleAgentsMute: []; pttStart: []; pttStop: []; listeningMode: [mode: ListeningMode]; pin: [name: string]; unpin: [name: string] }>();

// Geometry knobs. Each button keeps one width in every state, so a mode or
// mute change never moves its neighbours (the fixed-slot rule).
const METER_PX = 84;
const MIC_SLOT_PX = 172;
const AGENTS_SLOT_PX = 148;
const MODE_SEGMENT_PX = 62;
// The middle segment: its name, then the badges, "+" and the dashed badge.
const PIN_NAME_PX = 66; // "Pinned" with its left inset
const PIN_BADGE_PX = 22;
const PIN_GAP_PX = 4;
const PIN_DIVIDER_PX = 9; // the hairline before the dashed badge, with its air
const PIN_END_PX = 8; // right inset
const PIN_SLOTS = { wide: 4, narrow: 3 }; // badges before "+N"
const NARROW_WINDOW_PX = 1100;
const PIN_RESIZE_MS = 180;
const PICKER_PX = 252;

const MODE_HINTS: Record<ListeningMode, string> = {
  focus: "Hear only the conversation the mic is on - the others wait as unheard",
  pinned: "Hear the pinned conversations, and the one the mic is on",
  adhd: "Hear every conversation but the muted ones",
};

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

// Who is pinned. The daemon keeps the list in every mode; only Pinned mode
// hears it, so elsewhere the badges are dimmed and inert.
const narrowWindow = typeof window !== "undefined" && typeof window.matchMedia === "function" ? window.matchMedia(`(max-width:${NARROW_WINDOW_PX}px)`) : null;
const narrow = ref(!!narrowWindow?.matches);
const onNarrow = (event: MediaQueryListEvent) => { narrow.value = event.matches; };
narrowWindow?.addEventListener?.("change", onNarrow);
const slots = computed(() => props.badgeSlots ?? (narrow.value ? PIN_SLOTS.narrow : PIN_SLOTS.wide));
const pinLive = computed(() => listeningMode.value === "pinned");
const pins = computed(() => pinBadges(pinnedAgents(props.status), props.status?.active_agent, slots.value));
const guest = computed(() => heardViaMicOnly(props.status));
const face = (name: string) => pinFace(props.status, name);
const hue = (name: string) => { const { project } = face(name); return project ? { "--hue": projectHue(project) } : undefined; };
const isMic = (name: string) => name === props.status?.active_agent;
const isMuted = (name: string) => !!props.status?.muted_agents?.includes(name);
// The track's width, from the geometry: animatable, and one place to tune.
const pinTrackPx = computed(() => {
  const cells = pins.value.shown.length + (pins.value.more.length ? 1 : 0) + (pinLive.value ? 1 : 0); // "+" in Pinned mode
  return cells * PIN_BADGE_PX + Math.max(0, cells - 1) * PIN_GAP_PX + (guest.value ? PIN_DIVIDER_PX + PIN_BADGE_PX : 0);
});
// Nothing beside the name (Focus or ADHD, nothing pinned): a plain segment.
const pinBare = computed(() => pinTrackPx.value === 0);
const pinSegmentPx = computed(() => (pinBare.value ? MODE_SEGMENT_PX : PIN_NAME_PX + pinTrackPx.value + PIN_END_PX));
const kept = computed(() => (listeningMode.value === "focus" ? "Focus" : "ADHD"));
function badgeTitle(name: string) {
  const { label } = face(name);
  if (isMuted(name)) return `${label} - pinned, but muted by hand: silent in every mode`;
  if (!pinLive.value) return `${label} - pinned, kept while ${kept.value} is on`;
  return isMic(name) ? `${label} - pinned, the mic is here` : `${label} - pinned`;
}
const guestTitle = (name: string) => `${face(name).label} - not pinned · heard via the mic`;

// The "+" picker: an overlay of the conversations that are not pinned,
// closed by a pick, Escape or a click anywhere else.
const pickerOpen = ref(false);
const modesEl = ref<HTMLElement | null>(null);
const candidates = computed(() => pinCandidates(props.status).map(face));
const waitingFor = (name: string) => props.status?.queued_by_agent?.[name] || "";
function onOutside(event: PointerEvent) {
  if (modesEl.value && !modesEl.value.contains(event.target as Node)) closePicker();
}
function closePicker(refocus = false) {
  if (!pickerOpen.value) return;
  pickerOpen.value = false;
  document.removeEventListener("pointerdown", onOutside);
  if (refocus) modesEl.value?.querySelector<HTMLButtonElement>(".pinadd")?.focus();
}
async function togglePicker() {
  if (pickerOpen.value) return closePicker();
  if (!pinLive.value) return;
  pickerOpen.value = true;
  document.addEventListener("pointerdown", onOutside);
  await nextTick();
  modesEl.value?.querySelector<HTMLButtonElement>(".pinpicker button:not(:disabled)")?.focus();
}
function choose(name: string) {
  emit("pin", name);
  closePicker(true);
}
watch(pinLive, (on) => { if (!on) closePicker(); });
onBeforeUnmount(() => { closePicker(); narrowWindow?.removeEventListener?.("change", onNarrow); });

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
  <div class="voice" :style="{ '--meter': METER_PX + 'px', '--mic-slot': MIC_SLOT_PX + 'px', '--agents-slot': AGENTS_SLOT_PX + 'px', '--mode-segment': MODE_SEGMENT_PX + 'px', '--pin-name': PIN_NAME_PX + 'px', '--pin-badge': PIN_BADGE_PX + 'px', '--pin-gap': PIN_GAP_PX + 'px', '--pin-divider': PIN_DIVIDER_PX + 'px', '--pin-end': PIN_END_PX + 'px', '--pin-resize': PIN_RESIZE_MS + 'ms', '--picker': PICKER_PX + 'px' }">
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
      <span ref="modesEl" class="modes" role="group" aria-label="Who you hear" @keydown.esc="closePicker(true)">
        <button
          type="button" class="mode" data-mode="focus" :class="{ on: listeningMode === 'focus' }" :disabled="!status"
          :aria-pressed="listeningMode === 'focus'" :title="MODE_HINTS.focus" @click="pickListeningMode('focus')"
        >Focus</button>
        <!-- The middle segment: its name is the mode button; the pinned
             conversations sit beside it. Off, a click anywhere on it picks
             the mode and the badges are inert. -->
        <span class="pinseg" :class="{ on: pinLive, disabled: !status, bare: pinBare }" :style="{ width: pinSegmentPx + 'px' }" @click="status && pickListeningMode('pinned')">
          <button
            type="button" class="pinname" data-mode="pinned" :disabled="!status"
            :aria-pressed="pinLive" :title="MODE_HINTS.pinned" @click.stop="pickListeningMode('pinned')"
          >Pinned</button>
          <span class="pintrack" :class="{ off: !pinLive }" :style="{ width: pinTrackPx + 'px' }" role="group" aria-label="Pinned conversations" @click="pinLive && $event.stopPropagation()">
            <span v-for="name in pins.shown" :key="name" class="pinbadge" :class="{ mic: isMic(name), muted: isMuted(name), plain: !face(name).project }" :style="hue(name)" :title="badgeTitle(name)" :data-pin="name">
              {{ face(name).initials }}
              <button v-if="pinLive" type="button" class="unpin" :aria-label="`Unpin ${face(name).label}`" title="Unpin" @click.stop="emit('unpin', name)">✕</button>
            </span>
            <span v-if="pins.more.length" class="pinbadge more" :title="pins.more.map((name) => face(name).label).join(', ')">+{{ pins.more.length }}</span>
            <button
              v-if="pinLive" type="button" class="pinadd" :disabled="!status" title="Pin a conversation" aria-label="Pin a conversation…"
              aria-haspopup="menu" :aria-expanded="pickerOpen" @click.stop="togglePicker"
            >+</button>
            <template v-if="guest">
              <span class="pindivider" aria-hidden="true" />
              <span class="pinbadge guest mic" :class="{ plain: !face(guest).project }" :style="hue(guest)" :title="guestTitle(guest)" :data-guest="guest">{{ face(guest).initials }}</span>
            </template>
          </span>
        </span>
        <button
          type="button" class="mode" data-mode="adhd" :class="{ on: listeningMode === 'adhd' }" :disabled="!status"
          :aria-pressed="listeningMode === 'adhd'" :title="MODE_HINTS.adhd" @click="pickListeningMode('adhd')"
        >ADHD</button>
        <!-- The picker: an overlay (overlay, don't push), solid and shadowed. -->
        <div v-if="pickerOpen" class="pinpicker" role="menu" aria-label="Pin a conversation">
          <p class="pickhead">Pin a conversation</p>
          <button
            v-for="row in candidates" :key="row.name" type="button" class="pickrow" role="menuitem" :disabled="isMuted(row.name)"
            :title="isMuted(row.name) ? `${row.label} - muted by hand, silent in every mode: unmute it to pin` : `Pin ${row.label}`"
            @click="choose(row.name)"
          >
            <span class="pickproject" :class="{ plain: !row.project }" :style="hue(row.name)" aria-hidden="true">{{ row.project ? row.project.charAt(0).toUpperCase() : '?' }}</span>
            <span class="pickname">{{ row.label }}</span>
            <svg v-if="isMuted(row.name)" class="pickmute" viewBox="0 0 14 14" aria-label="muted">
              <path d="M2 5.2 L5 5.2 L8.2 2.6 L8.2 11.4 L5 8.8 L2 8.8 Z" fill="currentColor" />
              <line x1="10" y1="5" x2="13" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
              <line x1="13" y1="5" x2="10" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
            <span v-else class="pickcount" :title="waitingFor(row.name) ? `${waitingFor(row.name)} waiting` : undefined">{{ waitingFor(row.name) }}</span>
          </button>
          <p v-if="!candidates.length" class="pickempty">Every conversation is pinned</p>
        </div>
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
/* The two groups share a row while they fit; the Pinned segment can grow, so
   in a narrow window they wrap instead of running over their neighbours. */
.voice { display:flex; flex-wrap:wrap; justify-content:flex-end; align-items:center; gap:8px; }
.group { display:flex; align-items:center; gap:6px; margin:0; padding:2px 6px 6px; border:1px solid var(--line); border-radius:10px; min-width:0; }
legend { padding:0 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.meter { width:var(--meter); height:30px; flex:none; }
.meter :deep(canvas) { height:100%; min-height:0; }
.slot { height:40px; padding:0 12px; font:500 13px var(--sans); color:var(--ink); background:var(--surface-hover); border:1px solid var(--line-strong); white-space:nowrap; }
.slot:hover:not(:disabled) { border-color:var(--cyan); }
.mic { width:var(--mic-slot); }
.mic .keycap { flex:none; margin-left:6px; height:16px; padding:0 4px; box-sizing:border-box; font:9px/14px var(--mono, monospace); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-bottom-width:2px; border-radius:4px; }
.agents { width:var(--agents-slot); }
/* Who you hear: a three-segment switch. The picked one is lit in cyan, the
   UI's neutral - red stays for muting; Focus and Pinned mute nobody, the
   others wait. */
.modes { position:relative; display:flex; flex:none; }
.mode, .pinseg { position:relative; flex:none; height:40px; margin-left:-1px; box-sizing:border-box; font:600 13px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:0; }
.mode { width:var(--mode-segment); padding:0; }
.mode[data-mode="focus"] { margin-left:0; border-radius:7px 0 0 7px; }
.mode[data-mode="adhd"] { border-radius:0 7px 7px 0; }
.mode.on, .pinseg.on { z-index:1; color:var(--ink); background:var(--surface-hover); border-color:var(--cyan); }
.mode:hover:not(:disabled):not(.on), .pinseg:not(.on):not(.disabled):hover { color:var(--ink); }
/* The middle segment hugs its content: the width comes from the script's
   geometry and slides, so its neighbours never jump. It clips while it
   slides; the ✕ and the mic's bar stay inside its box. */
.pinseg { display:flex; align-items:center; overflow:hidden; cursor:pointer; transition:width var(--pin-resize) ease; }
.pinseg.on, .pinseg.disabled { cursor:default; }
.pinname { flex:none; align-self:stretch; width:var(--pin-name); padding:0 0 0 12px; box-sizing:border-box; font:inherit; color:inherit; text-align:left; background:none; border:0; cursor:inherit; }
.pinseg.bare .pinname { width:100%; padding:0; text-align:center; }
.pintrack { flex:none; display:flex; align-items:center; gap:var(--pin-gap); transition:width var(--pin-resize) ease; }
/* Focus or ADHD: the pins are kept, not heard - dimmed and inert. */
.pintrack.off { opacity:.35; pointer-events:none; }
/* A badge: initials on the project's hue; the mic's wears its green bar. */
.pinbadge { position:relative; flex:none; width:var(--pin-badge); height:var(--pin-badge); box-sizing:border-box; border-radius:5px; font:700 9px/var(--pin-badge) var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); cursor:default; }
.pinbadge.plain { color:var(--muted); background:var(--surface-hover); box-shadow:inset 0 0 0 1px var(--line-strong); }
.pinbadge.mic::after { content:""; position:absolute; left:5px; right:5px; bottom:-5px; height:3px; border-radius:2px; background:var(--green); }
/* Heard because of the mic, not pinned: an outline, not a filled badge. */
.pinbadge.guest { line-height:calc(var(--pin-badge) - 2px); color:var(--ink); background:transparent; border:1px dashed hsl(var(--hue, 0) 45% 50%); box-shadow:none; }
.pinbadge.guest.plain { border-color:var(--muted); }
/* Pinned, then muted by hand: red, as every mute; it is silent in every mode. */
.pinbadge.muted { line-height:calc(var(--pin-badge) - 2px); color:var(--red); background:transparent; border:1px solid var(--red); box-shadow:none; }
.pinbadge.more { line-height:calc(var(--pin-badge) - 2px); font-weight:600; color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); }
.unpin { position:absolute; top:-6px; right:-6px; z-index:1; display:none; width:14px; height:14px; padding:0; box-sizing:border-box; font:9px/12px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:50%; cursor:pointer; }
.pinbadge:hover .unpin, .pinbadge:focus-within .unpin { display:block; }
.unpin:hover, .unpin:focus-visible { color:var(--cyan); border-color:var(--cyan); }
.pinadd { flex:none; width:var(--pin-badge); height:var(--pin-badge); padding:0; box-sizing:border-box; font:600 14px/1 var(--sans); color:var(--muted); background:none; border:1px dashed var(--line-strong); border-radius:5px; cursor:pointer; }
.pinadd:hover:not(:disabled), .pinadd[aria-expanded="true"] { color:var(--cyan); border-color:var(--cyan); }
.pinadd:disabled { cursor:default; }
.pindivider { flex:none; width:1px; height:calc(var(--pin-badge) - 4px); margin:0 calc((var(--pin-divider) - 1px) / 2 - var(--pin-gap)); background:var(--line-strong); }
.pinpicker { position:absolute; top:calc(100% + 6px); left:var(--mode-segment); z-index:30; width:var(--picker); max-height:320px; overflow-y:auto; padding:6px; box-sizing:border-box; display:flex; flex-direction:column; gap:2px; background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:8px; box-shadow:0 8px 24px rgba(0,0,0,.35); }
.pickhead { margin:0; padding:2px 6px 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.pickrow { flex:none; display:grid; grid-template-columns:12px minmax(0,1fr) 22px; align-items:center; gap:8px; height:28px; padding:0 6px; font:13px var(--sans); text-align:left; color:var(--ink); background:none; border:0; border-radius:5px; cursor:pointer; }
.pickrow:hover:not(:disabled), .pickrow:focus-visible { background:var(--surface-hover); outline:none; }
.pickrow:disabled { color:var(--faint); cursor:default; }
.pickproject { width:12px; height:12px; border-radius:3px; font:700 8px/12px var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.pickproject.plain { color:var(--muted); background:var(--surface-hover); }
.pickname { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
.pickcount { justify-self:end; font:600 11px var(--sans); font-variant-numeric:tabular-nums; color:var(--waiting); }
.pickmute { justify-self:end; width:13px; height:13px; color:var(--red); }
.pickempty { margin:0; padding:6px; font-size:11px; color:var(--muted); }
@media (prefers-reduced-motion:reduce) { .pinseg, .pintrack { transition:none; } }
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
