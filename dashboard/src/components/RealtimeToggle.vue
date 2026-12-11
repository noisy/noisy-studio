<script setup lang="ts">
/** The viewed conversation's real-time session (2026-12-09): a real-time model
 * answers in about a second from the conversation's history and asks
 * the reasoning model for anything that needs the code; the reasoning
 * model's answers come back in the real-time model's voice. Several sessions
 * may be open, one per conversation: the selected conversation's session
 * hears the mic, the others wait parked. Labels never name the provider:
 * you keep working with the conversation, the real-time model only fronts it.
 * While live, a meter shows how full the model's context is - an ESTIMATE
 * from the text that went in when the provider reports no usage. In its last
 * minute unused, the box counts down with a Keep open. Presentational:
 * useRealtimeFront calls the daemon. */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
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
defineEmits<{ start: []; stop: []; keep: []; forget: [id: string] }>();

// The meter opens what fills the window (an overlay: the fixed slot never grows).
const showParts = ref(false);
const PART_LABELS = { instructions: "Instructions and character", history: "Conversation it started from", talk: "Talk since" } as const;
const partLabel = (part: { kind: string; title?: string }) =>
  part.kind === "brief" ? part.title || "Context" : PART_LABELS[part.kind as keyof typeof PART_LABELS] ?? part.kind;
const partShare = (tokens: number) => (props.meter ? Math.min(1, tokens / props.meter.contextLimitTokens) : 0);
const size = (tokens: number) => (tokens >= 1000 ? `${(tokens / 1000).toFixed(1)}k` : String(tokens));
const partsPanel = ref<HTMLElement | null>(null);
function closeOutside(event: PointerEvent) {
  if (!showParts.value || !(event.target instanceof Node)) return;
  const root = partsPanel.value?.closest(".realtime");
  if (root && !root.contains(event.target)) showParts.value = false;
}
onMounted(() => document.addEventListener("pointerdown", closeOutside));
onBeforeUnmount(() => document.removeEventListener("pointerdown", closeOutside));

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
      title="End real-time for this conversation: the microphone and its voice come back to Noisy Studio"
      @click="$emit('stop')"
    >
      ⚡ End real-time
    </button>
    <button
      v-else
      class="ctl live"
      :disabled="disabled"
      :title="parked
        ? 'Take the microphone back to real-time here. The conversation you are in now waits parked.'
        : 'Real-time: a fast intermediate voice model fronts this conversation. It answers in about a second '
          + 'from the conversation so far and hands anything that needs the code to the reasoning model, '
          + 'whose answers it then speaks. It takes the microphone; other conversations in real-time wait '
          + 'parked. About $4.80/h while listening.'"
      @click="$emit('start')"
    >
      {{ parked ? "⚡ Resume real-time" : "⚡ Start real-time" }}
    </button>
    <div class="info">
      <p v-if="here && !parked" class="role" title="Real-time answers; the reasoning model works in the background">Reasoning model in background</p>
      <p v-else-if="parked" class="role parked">
        <span class="role-text" title="Parked - answers wait here">Parked - answers wait here.</span>
        <button class="linkbtn" :disabled="disabled" @click="$emit('stop')">End</button>
      </p>
      <div v-if="here && closingIn != null" class="closing" title="Unused sessions close to stop billing; using it starts the time over">
        <span>Closes in {{ countdown }} unless used</span>
        <button class="linkbtn" :disabled="disabled" @click="$emit('keep')">Keep open</button>
      </div>
      <button
        v-else-if="here && !parked && meter"
        type="button"
        class="meter"
        :class="{ warn: share >= WARN_FROM }"
        :aria-expanded="showParts"
        :title="'What fills the context: click to see, and forget a brief. Estimated from the text the model has '
          + 'been given; past the window it silently forgets the start of the conversation.'"
        @click="showParts = !showParts"
      >
        <div class="bar"><div class="fill" :style="{ width: `${share * 100}%` }" /></div>
        <div class="numbers">
          <span :title="`Context ≈ ${thousands(meter.contextTokens)} of ${thousands(meter.contextLimitTokens)} tokens`"><span class="wide">Context </span>≈ {{ thousands(meter.contextTokens) }} / {{ thousands(meter.contextLimitTokens) }}</span>
          <span :title="`${meter.minutes.toFixed(1)} min · $${meter.costUsd.toFixed(2)}`"><span class="minutes">{{ meter.minutes.toFixed(1) }}</span><span class="unit"> min</span> · ${{ meter.costUsd.toFixed(2) }}</span>
        </div>
      </button>
      <p v-else-if="!here" class="note">Answers in about a second; the reasoning model is asked when needed.</p>
    </div>
    <div v-if="showParts && here && !parked && meter" ref="partsPanel" class="parts" role="dialog" aria-label="What fills the context"
      @keydown.escape="showParts = false">
      <p class="parts-title">Context ≈ {{ thousands(meter.contextTokens) }} of {{ thousands(meter.contextLimitTokens) }}</p>
      <ul>
        <li v-for="(part, i) in meter.parts ?? []" :key="part.id ?? `${part.kind}-${i}`" :class="part.kind">
          <span class="part-name" :title="partLabel(part)">{{ partLabel(part) }}</span>
          <span class="part-size">{{ size(part.tokens) }}</span>
          <button v-if="part.kind === 'brief' && part.id" type="button" class="linkbtn forget" :disabled="disabled"
            :title="`Take “${partLabel(part)}” out of the real-time model's context`" @click="$emit('forget', part.id)">Forget</button>
          <i class="part-bar" :style="{ width: `${partShare(part.tokens) * 100}%` }" />
        </li>
      </ul>
      <p v-if="!(meter.parts ?? []).some((part) => part.kind === 'brief')" class="parts-note">
        No briefs yet - the reasoning model adds them with brief_realtime.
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
.realtime .role { margin:0 0 6px; overflow:hidden; font-size:11px; color:var(--cyan); white-space:nowrap; text-overflow:ellipsis; } /* one line: the info slot is fixed */
.realtime .role.parked { display:flex; gap:6px; color:var(--muted); } /* the text gives way, End stays */
.realtime .role-text { min-width:0; overflow:hidden; text-overflow:ellipsis; }
.realtime .linkbtn { padding:0; border:0; background:none; font:inherit; color:var(--cyan); cursor:pointer; text-decoration:underline; }
.realtime .linkbtn:disabled { opacity:.45; cursor:not-allowed; }
/* Amber = degraded but working: still open, closing soon unless used. */
.realtime .closing { display:flex; justify-content:space-between; gap:8px; font-size:11px; color:var(--waiting); font-variant-numeric:tabular-nums; }
.realtime .bar { height:var(--meter-h); border-radius:2px; background:var(--line); overflow:hidden; }
.realtime .fill { height:100%; background:var(--cyan); }
/* Amber = degraded but working: the start of the talk is about to drop out. */
.realtime .meter.warn .fill { background:var(--waiting); }
.realtime .numbers { display:flex; justify-content:space-between; gap:8px; margin-top:6px; font-size:11px; color:var(--muted); font-variant-numeric:tabular-nums; white-space:nowrap; }
/* One line in the fixed slot at any rail width: below 230 px the word "Context" goes (its title keeps it). */
.realtime { container-type:inline-size; position:relative; z-index:2; } /* its breakdown covers the blocks below (see VoicePersona) */
/* The meter is a button now (it opens what fills the window); it still looks like the meter. */
.realtime button.meter { display:block; width:100%; padding:0; border:0; border-radius:0; background:none; color:inherit; font:inherit; text-align:left; cursor:pointer; }
.realtime button.meter:focus-visible { outline:2px solid var(--cyan); outline-offset:3px; border-radius:4px; }
/* What fills the window: an overlay under the block (overlay, don't push). */
.realtime .parts { position:absolute; left:0; right:0; top:calc(100% + 6px); z-index:30; box-sizing:border-box; padding:10px 12px; font-size:12px; background:var(--panel-solid, #202226); border:1px solid var(--line-strong); border-radius:8px; box-shadow:0 12px 28px #0006; }
.realtime .parts-title { margin:0 0 8px; color:var(--ink); font-weight:600; }
.realtime .parts ul { display:grid; gap:8px; margin:0; padding:0; list-style:none; }
.realtime .parts li { display:grid; grid-template-columns:minmax(0,1fr) auto auto; align-items:center; gap:2px 8px; }
.realtime .part-name { min-width:0; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; color:var(--muted); }
.realtime .brief .part-name { color:var(--ink); }
.realtime .part-size { color:var(--muted); font-variant-numeric:tabular-nums; }
.realtime .forget { font-size:11px; }
.realtime .part-bar { grid-column:1 / -1; height:3px; min-width:2px; border-radius:2px; background:var(--line-strong); }
.realtime .brief .part-bar { background:var(--cyan-dim); }
.realtime .parts-note { margin:8px 0 0; color:var(--muted); font-size:11px; line-height:1.4; }
@container (max-width: 229px) { .realtime .numbers .wide { display:none; } }
/* ...and below 180 px (the narrowest rail) minutes shorten to "61.5m"; the title keeps "min". */
@container (max-width: 179px) { .realtime .numbers .unit { display:none; } .realtime .numbers .minutes::after { content:"m"; } }
.realtime .meter.warn .numbers span:first-child { color:var(--waiting); }
</style>
