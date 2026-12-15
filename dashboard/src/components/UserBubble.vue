<script setup lang="ts">
import { computed } from "vue";
import { statusAllows, statusToState } from "../machines/chat";
import type { Utterance } from "../types";
import { conversationCard } from "../conversationCard";
import { partLabel } from "../messageParts";
import Bubble from "./Bubble.vue";
import { formatCost, statusChip } from "./bubbleStatus";
import { fullDateTime, relativeTime } from "./messageTime";
import { useNow } from "../composables/useNow";

// `parts`: a finished long message (#38) - every shown part, in order;
// `utterance` is the last of them and its status heads the stack.
const props = defineProps<{ utterance: Utterance; parts?: Utterance[] }>();
const emit = defineEmits<{ cancel: [utterance: Utterance] }>();

const card = computed(() => conversationCard(props.utterance));
const stack = computed(() => (props.parts?.length ? props.parts : null));
const first = computed(() => stack.value?.[0] ?? props.utterance);
// A part whose status differs from the header's says so in its own label.
const sections = computed(() => stack.value?.map((part) => {
  const chip = statusChip(part, "user").label;
  return {
    label: `Part ${part.part}${chip === card.value.statusLabel ? "" : ` · ${chip}`}`,
    text: conversationCard(part).text,
  };
}));
const notice = computed(() => {
  const state = statusToState("user", props.utterance);
  if (state !== "unavailable") return "";
  const detail = props.utterance.delivery_detail || "";
  // Historical cards can contain developer-facing connection diagnostics.
  if (/registration|register|endpoint|socket|inbox|hook/i.test(detail)) {
    return "Open this conversation in your agent and type and send any message—for example, ‘hello’—to reconnect voice delivery. No special command is needed.";
  }
  return detail || "Open this conversation in your agent and type and send any message to reconnect voice delivery. No special command is needed.";
});
const detail = computed(() => {
  const delivery = notice.value ? "" : props.utterance.delivery_detail;
  if (!stack.value) return [props.utterance.detail, delivery].filter(Boolean).join(" · ");
  const seconds = stack.value.reduce((total, part) => total + (part.duration_s ?? 0), 0);
  const count = stack.value.length;
  return [seconds ? `${seconds.toFixed(1)}s audio` : "", `${count} part${count === 1 ? "" : "s"}`, delivery].filter(Boolean).join(" · ");
});
const cost = computed(() => formatCost((stack.value ?? [props.utterance]).reduce((sum, part) => sum + part.cost_usd, 0)));
const pending = computed(() => !stack.value && !props.utterance.text);
// Cancel is offered exactly where the machine allows it: from the first
// second of recording until pickup (#27). On a stack it cancels every part
// still cancellable. A real-time session's transcript already reached its
// model: nothing to cancel there.
const recallable = computed(() => (stack.value ?? [props.utterance])
  .filter((part) => !part.live && statusAllows("user", part, "CANCEL")));
const now = useNow();
</script>

<template>
  <Bubble
    side="left"
    accent="amber"
    who="YOU"
    :tag="stack ? '' : partLabel(utterance)"
    :text="card.text"
    :sections="sections"
    :status-kind="card.statusKind"
    :status-label="card.statusLabel"
    :time="relativeTime(first.started_at, now)"
    :time-title="fullDateTime(first.started_at)"
    :cost="cost"
    :notice="notice"
    :detail="detail"
    :live="card.statusKind === 'rec'"
    :pending="pending"
    :cancelable="recallable.length > 0"
    @cancel="recallable.forEach((part) => emit('cancel', part))"
  />
</template>
