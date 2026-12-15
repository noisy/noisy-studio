<script setup lang="ts">
// The open conversation's line in Pinned mode (2026-12-15): why you hear
// it - pinned, or only because the mic is on it - and the way to pin or
// unpin it. Opening a conversation moves the mic there, so it is heard, but
// it is NOT pinned by that: this line offers a clear Pin.
//
// Shown only in Pinned mode, and then for every conversation at one height,
// so switching conversations never moves the log (the fixed-slot rule).
// Presentational: the daemon call is an intent (conversationActions).
import { computed } from "vue";
import type { DaemonStatus } from "../types";

const props = defineProps<{ status: DaemonStatus | null; agent: string | null }>();
const emit = defineEmits<{ pin: [name: string]; unpin: [name: string] }>();

// Geometry: one height in every state of the line.
const LINE_PX = 30;

type Line = "pinned" | "via-mic" | "waiting" | "muted";
const line = computed<Line | null>(() => {
  const { status, agent } = props;
  if (!status || !agent || status.listening_mode !== "pinned" || !(agent in (status.agents ?? {}))) return null;
  if (status.muted_agents?.includes(agent)) return "muted";
  if (status.pinned_agents?.includes(agent)) return "pinned";
  return agent === status.active_agent ? "via-mic" : "waiting";
});
const pinned = computed(() => !!props.agent && !!props.status?.pinned_agents?.includes(props.agent));
// The daemon is silent here whatever the pins say: never claim "you hear it".
const hushed = computed(() => {
  if (props.status?.voice_muted) return "all agents are muted";
  const live = props.status?.realtime_agent;
  return live && live !== props.agent ? "real-time has the speaker" : "";
});
const text = computed(() => ({
  pinned: hushed.value ? `Pinned · silent while ${hushed.value}` : "Pinned · you hear it wherever the mic is",
  "via-mic": hushed.value ? `Not pinned · silent while ${hushed.value}` : "Not pinned · heard via the mic",
  waiting: "Not pinned · its messages wait",
  muted: "Muted by hand · silent in every mode",
})[line.value ?? "pinned"]);
</script>

<template>
  <div v-if="line" class="pinline" :class="[line, { hushed: !!hushed }]" :style="{ '--pinline': LINE_PX + 'px' }" role="status">
    <span v-if="line === 'via-mic'" class="pinline-mic" aria-hidden="true" />
    <svg v-else class="pinline-glyph" viewBox="0 0 14 14" aria-hidden="true">
      <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" fill="currentColor" />
      <path v-if="line === 'muted'" d="M10 5 L13 9 M13 5 L10 9" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
      <path v-else-if="line === 'pinned' && !hushed" d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
    </svg>
    <span class="pinline-why">{{ text }}</span>
    <button v-if="pinned" type="button" class="pinline-act unpin" title="Unpin: hear it only while the mic is here" @click="emit('unpin', agent!)">Unpin</button>
    <button v-else-if="line !== 'muted'" type="button" class="pinline-act pin" title="Pin: keep hearing it after the mic moves on" @click="emit('pin', agent!)">
      <svg class="pinline-pin" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.2 1.6h3.6l-.5 3.1 1.8 1.9H2.9l1.8-1.9zM6 6.6v3.8" /></svg>Pin
    </button>
  </div>
</template>

<style scoped>
.pinline { flex:none; display:flex; align-items:center; gap:8px; height:var(--pinline); margin-bottom:8px; padding:0 4px 0 10px; box-sizing:border-box; font:12px var(--sans); color:var(--muted); border:1px solid var(--line); border-radius:8px; }
.pinline-why { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
/* The mic's green bar, as on its row: heard because you talk here. */
.pinline-mic { flex:none; width:3px; height:14px; border-radius:2px; background:var(--green); }
.pinline-glyph { flex:none; width:13px; height:13px; color:var(--faint); }
.pinned .pinline-glyph { color:var(--cyan); }
.pinned .pinline-why { color:var(--ink); }
/* Pinned, but nothing plays now (all agents muted, or real-time has the
   speaker): the plain speaker, no lit waves, a quiet line. */
.pinned.hushed .pinline-glyph { color:var(--faint); }
.pinned.hushed .pinline-why { color:var(--muted); }
.muted .pinline-glyph { color:var(--red); }
.pinline-act { flex:none; display:inline-flex; align-items:center; gap:4px; height:22px; padding:0 10px; font:600 11px var(--sans); background:none; border:1px solid var(--line-strong); border-radius:6px; cursor:pointer; white-space:nowrap; }
/* Pin is the line's point: cyan, the chrome colour of a picked mode. */
.pinline-act.pin { color:var(--cyan); border-color:var(--cyan); }
.pinline-act.pin:hover, .pinline-act.pin:focus-visible { color:var(--ink); background:var(--surface-hover); }
.pinline-act.unpin { color:var(--muted); }
.pinline-act.unpin:hover, .pinline-act.unpin:focus-visible { color:var(--cyan); border-color:var(--cyan); }
.pinline-pin { width:11px; height:11px; fill:none; stroke:currentColor; stroke-width:1.4; stroke-linecap:round; stroke-linejoin:round; }
</style>
