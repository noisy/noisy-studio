<script setup lang="ts">
import { computed } from "vue";
import type { Utterance } from "../types";
import AgentBubble from "./AgentBubble.vue";
import RealtimeActionRow from "./RealtimeActionRow.vue";
import UserBubble from "./UserBubble.vue";
import { parseRealtimeRelay } from "./realtimeRelay";

// `parts`: the stacked parts of a finished long message (#38), shown as one card.
const props = withDefaults(defineProps<{ utterance: Utterance; parts?: Utterance[]; playing?: boolean; paused?: boolean; tint?: "normal" | "green" | "purple" | "red"; label?: string }>(), {
  tint: "green",
  label: "",
  playing: false,
  paused: false,
});
defineEmits<{
  replay: [utterance: Utterance];
  cancel: [utterance: Utterance];
  pause: [utterance: Utterance];
  skip: [utterance: Utterance];
}>();

// The real-time model's actions (what it asked the reasoning model) are not
// your words: an event row on its side, not a bubble.
const relay = computed(() => (props.utterance.role === "user" ? parseRealtimeRelay(props.utterance.text) : null));

function sysTime(epochSeconds: number): string {
  const d = new Date(epochSeconds * 1000);
  return [d.getHours(), d.getMinutes()].map((n) => String(n).padStart(2, "0")).join(":");
}
</script>

<template>
  <!-- System rows: small inline annotations (mic switched, …) that sit in
       the timeline so oddities right below them explain themselves —
       informative, never an alarm. -->
  <div v-if="utterance.role === 'system'" class="sysrow">
    <span>{{ utterance.text }}<template v-if="utterance.detail"> · {{ utterance.detail }}</template> · {{ sysTime(utterance.committed_at) }}</span>
  </div>
  <!-- Live talk (a real-time model fronting the conversation): the same
       bubbles, narrower and lighter, so the reasoning model's own turns
       stand out beside the quick exchanges. -->
  <RealtimeActionRow v-else-if="relay" :utterance="utterance" :relay="relay" />
  <UserBubble
    v-else-if="utterance.role === 'user'"
    :class="{ live: utterance.live }"
    :utterance="utterance"
    :parts="parts"
    @cancel="$emit('cancel', $event)"
  />
  <AgentBubble
    :class="{ live: utterance.live }"
    :tint="tint"
    :label="label"
    v-else
    :utterance="utterance"
    :playing="playing"
    :paused="paused"
    @replay="$emit('replay', $event)"
    @pause="$emit('pause', $event)"
    @skip="$emit('skip', $event)"
  />
</template>

<style scoped>
/* Alignment stays with the bubble (align-self by side); only width and weight change. */
.live { max-width: 80%; opacity: 0.86; }
.sysrow {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 11px;
  letter-spacing: normal;
  color: var(--muted);
  text-transform: none;
}
.sysrow::before,
.sysrow::after {
  content: "";
  flex: 1;
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--line), transparent);
}
</style>
