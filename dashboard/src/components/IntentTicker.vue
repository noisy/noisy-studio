<script setup lang="ts">
defineProps<{ labels: string[]; offline: boolean; failure: string }>();
defineEmits<{ dismiss: [] }>();
</script>

<template>
  <aside v-if="labels.length || failure" class="intent-ticker">
    <div v-if="labels.length" role="status">{{ offline ? "Queued until reconnect" : "Pending" }} · {{ labels.join(", ") }}</div>
    <div v-if="failure" role="alert">{{ failure }} <button type="button" @click="$emit('dismiss')">Dismiss</button></div>
  </aside>
</template>

<style scoped>
.intent-ticker {
  position: fixed; bottom: 36px; right: 16px; z-index: 10000;
  max-width: min(460px, 85vw); overflow-wrap: anywhere;
  padding: 8px 12px; background: var(--panel-solid); border: 1px solid var(--line);
  border-radius: 6px; color: var(--waiting); font: 12px/1.5 var(--sans);
  pointer-events: none;
}
[role=alert] { color: var(--red); }
button { pointer-events: auto; color: var(--cyan); background: none; border: 0; cursor: pointer; font: inherit; }
</style>
