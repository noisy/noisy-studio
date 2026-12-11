<script setup lang="ts">
/** A scheme at a glance, for the overview: its name and idea, the marks,
 *  the palette, five rows of the conversation list (one of each signal)
 *  and one bubble from each side. */
import { computed } from "vue";
import AgentTabs from "../../components/AgentTabs.vue";
import ConversationLog from "../../components/ConversationLog.vue";
import { MINI_FEED, MINI_LIST_ARGS } from "./fixtures";
import SchemeFrame from "./SchemeFrame.vue";
import SchemeMark from "./SchemeMark.vue";
import SchemePalette from "./SchemePalette.vue";
import { SCHEMES, type SchemeId } from "./schemes";

const props = defineProps<{ scheme: SchemeId }>();
const meta = computed(() => SCHEMES.find((s) => s.id === props.scheme)!);
</script>

<template>
  <SchemeFrame :scheme="scheme" class="card">
    <header class="card-head">
      <SchemeMark :colors="meta.mark.app" :size="40" />
      <div class="card-name">
        <h2>{{ meta.name }}</h2>
        <p>{{ meta.idea }}</p>
      </div>
      <SchemeMark :colors="meta.mark.dev" :size="22" class="dev" />
    </header>
    <SchemePalette :scheme="scheme" compact />
    <div class="card-body">
      <div class="list"><AgentTabs v-bind="MINI_LIST_ARGS" /></div>
      <div class="log">
        <p class="bubbles-note">{{ meta.bubbles }}</p>
        <ConversationLog :utterances="MINI_FEED" />
      </div>
    </div>
  </SchemeFrame>
</template>

<style scoped>
.card { display:grid; gap:14px; padding:18px; border-radius:16px; border:1px solid var(--line); }
.card-head { display:flex; align-items:center; gap:12px; }
.card-name { flex:1; min-width:0; }
h2 { margin:0; font:650 17px/1.2 var(--sans); letter-spacing:-.3px; color:var(--ink); }
.card-name p { margin:2px 0 0; font-size:12px; color:var(--muted); }
.dev { align-self:flex-start; }
.card-body { display:grid; grid-template-columns:232px minmax(0, 1fr); gap:14px; align-items:start; }
.list { padding:6px 0; border-radius:10px; background:var(--bg0); }
.log { display:flex; flex-direction:column; min-width:0; padding:12px; border-radius:var(--radius); background:var(--panel); border:1px solid var(--line); }
.bubbles-note { margin:0 0 10px; font-size:11px; color:var(--muted); }
/* The feed reserves room for a live bubble; the excerpt has none. */
.log :deep(.feed) { padding-bottom:0 !important; }
</style>
