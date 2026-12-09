<script setup lang="ts">
/** Talk to this conversation live through Grok (proof of concept,
 * 2026-12-09). Grok answers in about a second from the conversation's
 * history and asks the agent for anything that needs the code; the agent's
 * answers come back through Grok's voice. One live session at a time - it
 * owns the microphone - so on another conversation the button moves it here.
 * Presentational: App.vue calls the daemon. */
defineProps<{
  /** Grok is live on THIS conversation. */
  here: boolean;
  /** The conversation Grok is live on elsewhere, or "" when none. */
  elsewhere: string;
  disabled: boolean;
}>();
defineEmits<{ start: []; stop: [] }>();
</script>

<template>
  <div class="realtime">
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
      :title="'Grok answers in about a second from this conversation and asks the agent for the rest. '
        + 'It takes the microphone while live. Costs $4.80/h while open.'"
      @click="$emit('start')"
    >
      {{ elsewhere ? "⚡ Move Grok live here" : "⚡ Talk live with Grok" }}
    </button>
    <p class="note">
      <template v-if="here">Grok is listening. The agent's answers come through Grok.</template>
      <template v-else-if="elsewhere">Grok is live in „{{ elsewhere }}”.</template>
      <template v-else>Fast replies; the agent is asked when needed.</template>
    </p>
  </div>
</template>

<style scoped>
/* Full rail width, so a label swap never moves anything (fixed-slot rule). */
.realtime .live { width:100%; color:var(--cyan); }
/* Picked = cyan plate, like the Focus | ADHD switch: being live is a mode, not a mute. */
.realtime .live.on { border-color:var(--cyan); color:var(--ink); background:var(--surface-hover); }
.realtime .live:disabled { opacity:.45; cursor:not-allowed; }
.realtime .note { margin:8px 0 0; font-size:11px; color:var(--muted); }
</style>
