<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";

const props = withDefaults(
  defineProps<{
    activity: { text: string; at: number } | null;
    /** The card being spoken is rendered in this feed — drop the quote. */
    playingCardVisible?: boolean;
  }>(),
  { playingCardVisible: false },
);

// The age ticks locally between polls so the line feels alive.
const now = ref(Date.now() / 1000);
let ticker: ReturnType<typeof setInterval> | undefined;
onMounted(() => {
  ticker = setInterval(() => (now.value = Date.now() / 1000), 1000);
});
onUnmounted(() => clearInterval(ticker));

const age = computed(() => {
  if (!props.activity) return "";
  const seconds = Math.max(0, now.value - props.activity.at);
  return seconds < 60 ? `${Math.floor(seconds)}s` : `${Math.floor(seconds / 60)}m`;
});

// While the spoken card itself is on screen (▶ PLAYING right above this
// line), quoting the speech again would double it — keep only the act.
// The full quote stays for feeds where the card is absent (another tab).
const label = computed(() => {
  if (!props.activity) return "";
  if (props.playingCardVisible && props.activity.text.startsWith("SPEAKING")) {
    return "SPEAKING";
  }
  return props.activity.text;
});
</script>

<template>
  <!-- One-line pseudo-bubble at the bottom of the feed: explains a missing
       reply ("he's busy doing X") right where you'd expect the reply. -->
  <div
    v-if="activity"
    class="busyrow"
    title="The agent receives your speech while working and replies when ready."
  >
    <span class="pulse" />
    <span class="txt">Agent activity — {{ label }}</span>
    <span class="age">{{ age }}</span>
  </div>
</template>

<style scoped>
.busyrow {
  align-self: flex-end;
  display: flex;
  align-items: center;
  justify-content: flex-start;
  text-align: left;
  gap: 9px;
  max-width: 88%;
  padding: 6px 12px;
  font-size: 11px;
  letter-spacing: normal;
  color: var(--muted);
  border: 1px dashed color-mix(in srgb, var(--violet) 35%, transparent);
  border-left: 2px solid var(--violet-dim);
  background: color-mix(in srgb, var(--violet) 4%, transparent);
  border-radius: 8px;
}
.pulse {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  flex: none;
  background: var(--violet);
  box-shadow: none;
  animation: none;
}
.txt {
  color: color-mix(in srgb, var(--violet) 75%, transparent);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.age { flex: none; color: var(--faint); }
@keyframes act-pulse { 50% { opacity: 0.35; } }
</style>
