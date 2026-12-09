<script setup lang="ts">
/** The viewed conversation's live session (2026-12-09): a real-time model
 * (Grok) answers in about a second from the conversation's history and asks
 * the reasoning model for anything that needs the code; the reasoning
 * model's answers come back in the real-time model's voice. Several sessions
 * may be open, one per conversation: the selected conversation's session
 * hears the mic, the others wait parked. Labels name the session, not Grok:
 * you keep working with the conversation, the real-time model only fronts it.
 * While live, a meter shows how full the model's context is - an ESTIMATE
 * from the text that went in when the provider reports no usage. In its last
 * minute unused, the box counts down with a Keep open. Presentational:
 * useRealtimeFront calls the daemon. */
import { computed } from "vue";
import type { RealtimeMeter } from "../composables/useRealtimeFront";

/** The info area under the button holds the note, or - with a session - who
 * answers plus the meter or the closing countdown, so a state change never
 * changes the box's height (fixed-slot rule). */
const INFO_HEIGHT_PX = 50; // one role line + the meter, measured in Storybook (49 px)
const METER_HEIGHT_PX = 4;
/** Amber from here: the start of the conversation is about to be forgotten. */
const WARN_FROM = 0.75;

const props = withDefaults(defineProps<{
  /** The viewed conversation has a live session. */
  here: boolean;
  /** ...but it is parked: the mic is on another conversation. */
  parked?: boolean;
  /** The session's numbers. */
  meter?: RealtimeMeter | null;
  /** Seconds until it closes for being unused (its last minute), else null. */
  closingIn?: number | null;
  disabled: boolean;
}>(), { parked: false, meter: null, closingIn: null });
defineEmits<{ start: []; stop: []; keep: [] }>();

const share = computed(() =>
  props.meter ? Math.min(1, props.meter.contextTokens / props.meter.contextLimitTokens) : 0);
const thousands = (tokens: number) => `${Math.round(tokens / 1000)}k`;
const countdown = computed(() => {
  const seconds = Math.max(0, Math.round(props.closingIn ?? 0));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
});
</script>

<template>
  <div class="realtime" :style="{ '--info-h': `${INFO_HEIGHT_PX}px`, '--meter-h': `${METER_HEIGHT_PX}px` }">
    <button
      v-if="here && !parked"
      class="ctl live on"
      :disabled="disabled"
      title="End this conversation's live session: the microphone and its voice come back to Noisy Studio"
      @click="$emit('stop')"
    >
      ■ End live session
    </button>
    <button
      v-else
      class="ctl live"
      :disabled="disabled"
      :title="parked
        ? 'Take the microphone back to this live session. The one you are in now waits parked.'
        : 'A real-time model (Grok) answers in about a second from this conversation and asks the reasoning model '
          + 'for the rest. It takes the microphone; other live sessions wait parked. About $4.80/h while listening.'"
      @click="$emit('start')"
    >
      {{ parked ? "⚡ Resume live session" : "⚡ Start live session" }}
    </button>
    <div class="info">
      <p v-if="here && !parked" class="role">Grok live · reasoning model in background</p>
      <p v-else-if="parked" class="role parked">
        Parked - answers wait here.
        <button class="linkbtn" :disabled="disabled" @click="$emit('stop')">End</button>
      </p>
      <div v-if="here && closingIn != null" class="closing" title="Unused sessions close to stop billing; using it starts the time over">
        <span>Closes in {{ countdown }} unless used</span>
        <button class="linkbtn" :disabled="disabled" @click="$emit('keep')">Keep open</button>
      </div>
      <div
        v-else-if="here && !parked && meter"
        class="meter"
        :class="{ warn: share >= WARN_FROM }"
        :title="'Estimated from the text the model has been given when the provider reports no usage. '
          + 'Past the window it silently forgets the start of the conversation.'"
      >
        <div class="bar"><div class="fill" :style="{ width: `${share * 100}%` }" /></div>
        <div class="numbers">
          <span>Context ≈ {{ thousands(meter.contextTokens) }} / {{ thousands(meter.contextLimitTokens) }} tokens</span>
          <span>{{ meter.minutes.toFixed(1) }} min · ${{ meter.costUsd.toFixed(2) }}</span>
        </div>
      </div>
      <p v-else-if="!here" class="note">Fast replies from a real-time model; the reasoning model is asked when needed.</p>
    </div>
  </div>
</template>

<style scoped>
/* Full rail width, so a label swap never moves anything (fixed-slot rule). */
.realtime .live { width:100%; color:var(--cyan); }
/* Picked = cyan plate, like the Focus | ADHD switch: being live is a mode, not a mute. */
.realtime .live.on { border-color:var(--cyan); color:var(--ink); background:var(--surface-hover); }
.realtime .live:disabled { opacity:.45; cursor:not-allowed; }
.realtime .info { height:var(--info-h); margin-top:8px; }
.realtime .note { margin:0; font-size:11px; color:var(--muted); }
.realtime .role { margin:0 0 6px; font-size:11px; color:var(--cyan); }
.realtime .role.parked { color:var(--muted); }
.realtime .linkbtn { padding:0; border:0; background:none; font:inherit; color:var(--cyan); cursor:pointer; text-decoration:underline; }
.realtime .linkbtn:disabled { opacity:.45; cursor:not-allowed; }
/* Amber = degraded but working: still open, closing soon unless used. */
.realtime .closing { display:flex; justify-content:space-between; gap:8px; font-size:11px; color:var(--amber); font-variant-numeric:tabular-nums; }
.realtime .bar { height:var(--meter-h); border-radius:2px; background:var(--line); overflow:hidden; }
.realtime .fill { height:100%; background:var(--cyan); }
/* Amber = degraded but working: the start of the talk is about to drop out. */
.realtime .meter.warn .fill { background:var(--amber); }
.realtime .numbers { display:flex; justify-content:space-between; margin-top:6px; font-size:11px; color:var(--muted); font-variant-numeric:tabular-nums; }
.realtime .meter.warn .numbers span:first-child { color:var(--amber); }
</style>
