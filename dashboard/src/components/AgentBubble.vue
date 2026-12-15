<script setup lang="ts">
import { computed } from "vue";
import { statusAllows } from "../machines/chat";
import type { Utterance } from "../types";
import Bubble from "./Bubble.vue";
import { formatCost, statusChip } from "./bubbleStatus";
import { bubbleIdentity } from "./bubbleIdentity";
import { replyText } from "../conversationCard";
import { realtimeAnswerSummary } from "./realtimeRelay";
import { fullDateTime, relativeTime } from "./messageTime";
import { useNow } from "../composables/useNow";

const props = withDefaults(
  defineProps<{ utterance: Utterance; playing?: boolean; paused?: boolean;
    /** Palette color for this speaker's bubbles (from status.speaker_colors).
     *  "normal" renders the main agent's own look, no guest surface. */
    tint?: "normal" | "green" | "purple" | "red";
    /** Free bubble title (from status.speaker_labels); overrides the
     *  default speaker + agent header. */
    label?: string }>(),
  { playing: false, paused: false, tint: "green", label: "" },
);
defineEmits<{ replay: [utterance: Utterance]; pause: [utterance: Utterance]; skip: [utterance: Utterance] }>();

const chip = computed(() => statusChip(props.utterance, "claude"));
const pending = computed(() => !props.utterance.text);
const identity = computed(() => bubbleIdentity(props.utterance, props));
// Replay = re-entering synthesis; the machine knows which cards allow that
// (played or parked UNHEARD — mid-synthesis re-queues on its own, an
// errored card has nothing worth repeating).
const replayable = computed(
  () => statusAllows("claude", props.utterance, "REPLAY") && !!props.utterance.text,
);
const now = useNow();
// Voiced by a real-time session in its own words: folded to its first sentence.
const viaRealtime = computed(() => realtimeAnswerSummary(props.utterance.status, props.utterance.text));
</script>

<template>
  <Bubble
    side="right"
    v-bind="identity"
    :summary="viaRealtime"
    :voice="utterance.voice"
    :text="replyText(utterance)"
    :status-kind="chip.kind"
    :status-label="chip.label"
    :time="relativeTime(utterance.started_at, now)"
    :time-title="fullDateTime(utterance.started_at)"
    :cost="formatCost(utterance.cost_usd)"
    :detail="utterance.detail"
    :pending="pending"
    :replayable="replayable"
    :playing="playing"
    :paused="paused"
    @replay="$emit('replay', utterance)"
    @pause="$emit('pause', utterance)"
    @skip="$emit('skip', utterance)"
  />
</template>
