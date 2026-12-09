<script setup lang="ts">
/** A live session for this conversation (2026-12-09): a real-time model
 * (Grok) answers in about a second from the conversation's history and asks
 * the reasoning model for anything that needs the code; the reasoning
 * model's answers come back in the real-time model's voice. One live session
 * at a time - it owns the microphone - so on another conversation the button
 * moves it here. Labels name the session, not Grok: you keep working with
 * the conversation, the real-time model only fronts it.
 * While live, a meter shows how full Grok's context is: an ESTIMATE from the
 * text that went in, since the API reports no usage. Presentational:
 * useRealtimeFront calls the daemon. */
import { computed } from "vue";
import type { RealtimeMeter } from "../composables/useRealtimeFront";

/** The info area under the button holds either the note, or - while live -
 * who answers plus the meter, so going live never changes the box's height
 * (fixed-slot rule). */
const INFO_HEIGHT_PX = 44;
const METER_HEIGHT_PX = 4;
/** Amber from here: the start of the conversation is about to be forgotten. */
const WARN_FROM = 0.75;

const props = defineProps<{
  /** Grok is live on THIS conversation. */
  here: boolean;
  /** The conversation Grok is live on elsewhere, or "" when none. */
  elsewhere: string;
  /** The live session's numbers, when they are about this conversation. */
  meter?: RealtimeMeter | null;
  disabled: boolean;
}>();
defineEmits<{ start: []; stop: [] }>();

const share = computed(() =>
  props.meter ? Math.min(1, props.meter.contextTokens / props.meter.contextLimitTokens) : 0);
const thousands = (tokens: number) => `${Math.round(tokens / 1000)}k`;
</script>

<template>
  <div class="realtime" :style="{ '--info-h': `${INFO_HEIGHT_PX}px`, '--meter-h': `${METER_HEIGHT_PX}px` }">
    <button
      v-if="here"
      class="ctl live on"
      :disabled="disabled"
      title="End the live session: the microphone and this conversation's voice come back to Noisy Studio"
      @click="$emit('stop')"
    >
      ■ End live session
    </button>
    <button
      v-else
      class="ctl live"
      :disabled="disabled"
      :title="'A real-time model (Grok) answers in about a second from this conversation and asks the reasoning model '
        + 'for the rest. It takes the microphone while live. Costs about $4.80/h while open.'"
      @click="$emit('start')"
    >
      {{ elsewhere ? "⚡ Move live session here" : "⚡ Start live session" }}
    </button>
    <div class="info">
      <p v-if="here" class="role">Grok answers live · the reasoning model works in the background</p>
      <div
        v-if="here && meter"
        class="meter"
        :class="{ warn: share >= WARN_FROM }"
        :title="'Estimated from the text Grok has been given - the API reports no usage. '
          + 'Past the window Grok silently forgets the start of the conversation.'"
      >
        <div class="bar"><div class="fill" :style="{ width: `${share * 100}%` }" /></div>
        <div class="numbers">
          <span>Context ≈ {{ thousands(meter.contextTokens) }} / {{ thousands(meter.contextLimitTokens) }} tokens</span>
          <span>{{ meter.minutes.toFixed(1) }} min · ${{ meter.costUsd.toFixed(2) }}</span>
        </div>
      </div>
      <p v-else-if="!here" class="note">
        <template v-if="elsewhere">The live session is in „{{ elsewhere }}”.</template>
        <template v-else>Fast replies from a real-time model; the reasoning model is asked when needed.</template>
      </p>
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
.realtime .bar { height:var(--meter-h); border-radius:2px; background:var(--line); overflow:hidden; }
.realtime .fill { height:100%; background:var(--cyan); }
/* Amber = degraded but working: the start of the talk is about to drop out. */
.realtime .meter.warn .fill { background:var(--amber); }
.realtime .numbers { display:flex; justify-content:space-between; margin-top:6px; font-size:11px; color:var(--muted); font-variant-numeric:tabular-nums; }
.realtime .meter.warn .numbers span:first-child { color:var(--amber); }
</style>
