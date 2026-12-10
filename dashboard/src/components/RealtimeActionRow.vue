<script setup lang="ts">
// What the real-time model did on your behalf: a question it forwarded to the
// reasoning model, a request for context, a batch of the live talk. Not your
// words, so not a bubble - an event row (like "mic switched") on the right,
// the real-time model's side: one line of the key information, the full
// instruction on click, which you will rarely need.
import { computed, ref } from "vue";
import type { Utterance } from "../types";
import type { RealtimeRelay } from "./realtimeRelay";
import { fullDateTime, relativeTime } from "./messageTime";
import { useNow } from "../composables/useNow";

const props = defineProps<{ utterance: Utterance; relay: RealtimeRelay }>();
const open = ref(false);
const now = useNow();
const line = computed(() => ({
  question: `Asked: ${props.relay.title}`,
  context: `Asked for context: ${props.relay.title}`,
  talk: "Sent the live talk to the reasoning model",
})[props.relay.kind]);
</script>

<template>
  <div class="rt-action">
    <button type="button" class="rt-line" :aria-expanded="open" :title="open ? 'Fold' : 'Show what the reasoning model received'" @click="open = !open">
      <svg class="bolt" viewBox="0 0 14 14" aria-label="real-time"><path d="M8.2 1 L3 8 L6.6 8 L5.6 13 L11 5.6 L7.4 5.6 Z" fill="currentColor" /></svg>
      <span class="rt-text">{{ line }}</span>
      <span class="rt-time" :title="fullDateTime(utterance.started_at)">{{ relativeTime(utterance.started_at, now) }}</span>
    </button>
    <p v-if="open" class="rt-full">{{ utterance.text }}</p>
  </div>
</template>

<style scoped>
/* Right-aligned: the real-time model's side. Small and muted like the system rows. */
.rt-action { display:flex; flex-direction:column; align-items:flex-end; }
.rt-line { display:flex; align-items:center; gap:8px; max-width:80%; min-width:0; padding:2px 0; border:0; background:none; font:12px var(--sans); color:var(--muted); text-align:right; cursor:pointer; }
.rt-line::before { content:""; flex:none; width:40px; height:1px; background:linear-gradient(90deg, transparent, var(--line)); }
.rt-line:hover .rt-text { color:var(--ink); }
.rt-line:focus-visible { outline:2px solid var(--cyan); outline-offset:2px; border-radius:4px; }
.bolt { flex:none; width:11px; height:11px; color:var(--cyan); }
.rt-text { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.rt-time { flex:none; font-variant-numeric:tabular-nums; }
.rt-full { max-width:80%; margin:4px 0 2px; padding:8px 10px; font:12px/1.5 var(--sans); color:var(--muted); white-space:pre-wrap; text-align:left; border-right:2px solid var(--cyan-dim); background:color-mix(in srgb, var(--cyan) 4%, transparent); border-radius:6px 0 0 6px; }
</style>
