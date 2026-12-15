<script setup lang="ts">
/** The agent is stuck until you act in its own window: what it asks, the
 *  choices, and for how long. It stands where the reply would appear, in the
 *  conversation log and (compact) in the widget. Nothing here is a button:
 *  the app cannot answer for you. */
import { computed } from "vue";
import { useNow } from "../composables/useNow";
import type { WaitingForUser } from "../types";
import { waitTitle } from "../waitingForUser";
import { waitLabel } from "./tabDetails";

const props = defineProps<{ wait: WaitingForUser; compact?: boolean }>();

const now = useNow();
const waited = computed(() => waitLabel(props.wait.since, now.value));
// Claude Code sends nothing when you approve: the wait ends with the tool.
const hint = computed(() =>
  props.wait.kind === "permission"
    ? "Approve or refuse it in the agent's own window. If you already have, this clears when the command ends."
    : "Answer in the agent's own window. Until then it cannot hear you.",
);
</script>

<template>
  <section class="waitcard" :class="{ compact }" role="status">
    <header><span class="mark" aria-hidden="true">?</span><strong>{{ waitTitle(wait) }}</strong><span class="age">{{ waited }}</span></header>
    <p v-if="wait.text" class="ask">{{ wait.text }}</p>
    <!-- Numbered as in the agent's window, where the number picks one. -->
    <ol v-if="wait.options.length" class="choices">
      <li v-for="(option, index) in wait.options" :key="index"><b>{{ index + 1 }}</b> {{ option }}</li>
    </ol>
    <p v-if="wait.more" class="hint">+{{ wait.more }} more {{ wait.more === 1 ? "question" : "questions" }}</p>
    <p v-if="!compact" class="hint">{{ hint }}</p>
  </section>
</template>

<style scoped>
/* The busy line's place and side, in amber: waiting for you. */
.waitcard { align-self:flex-end; box-sizing:border-box; max-width:88%; padding:9px 12px; display:flex; flex-direction:column; gap:6px; color:var(--ink); font:13px/1.4 var(--sans); text-align:left; background:color-mix(in srgb, var(--waiting) 7%, var(--panel-solid)); border:1px solid color-mix(in srgb, var(--waiting) 45%, transparent); border-left:2px solid var(--waiting); border-radius:8px; }
.waitcard p, .choices { margin:0; }
header { display:flex; align-items:center; gap:7px; font-size:12px; color:var(--waiting); }
strong { font-weight:600; }
.mark { flex:none; width:14px; height:14px; border-radius:50%; background:var(--waiting); color:var(--bg0); font:700 10px/14px var(--sans); text-align:center; }
.age { margin-left:auto; padding-left:12px; font-variant-numeric:tabular-nums; }
.ask { overflow-wrap:anywhere; }
.choices { padding:0; list-style:none; display:flex; flex-wrap:wrap; gap:2px 14px; }
.choices b { color:var(--waiting); font-weight:600; font-variant-numeric:tabular-nums; }
.hint { color:var(--muted); font-size:11px; }
.compact { max-width:100%; padding:7px 10px; gap:4px; }
</style>
