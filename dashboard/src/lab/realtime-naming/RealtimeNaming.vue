<script setup lang="ts">
/** Lab board (2026-12-10): naming and switching a real-time session - three
 * proposals, simulated with the real dashboard components (header, the
 * conversation log, the session box) and local state instead of the daemon.
 * No provider name and no "live" anywhere: the mode is "Real-time", the
 * bubbles of its voice model are signed REAL-TIME, the conversation's own
 * model stays the reasoning model.
 *
 * - A: "⚡ Start real-time" button (today's box); the explanation in its tooltip.
 * - B: "Real-time [Off | On]" switch with ⓘ in the panel, like Focus | ADHD.
 * - C: a short "⚡ Real-time" button; a banner above the conversation.
 *
 * Click to switch; "Simulate" shows parking (you picked another
 * conversation) and the last unused minute. The pick goes into the real
 * components and this board is deleted. */
import { computed, ref } from "vue";
import ConversationLog from "../../components/ConversationLog.vue";
import HeaderVoiceControls from "../../components/HeaderVoiceControls.vue";
import RealtimeToggle from "../../components/RealtimeToggle.vue";
import type { DaemonStatus, Utterance } from "../../types";

const props = defineProps<{ variant: "A" | "B" | "C" }>();

type Mode = "off" | "on" | "parked";
const mode = ref<Mode>("on");
const closingIn = ref<number | null>(null);
const popover = ref(false);

const EXPLANATION =
  "Real-time: a fast intermediate voice model fronts this conversation. It answers in about a second " +
  "from the conversation so far and hands anything that needs the code to the reasoning model, whose " +
  "answers it then speaks. It takes the microphone; other conversations in real-time wait parked. " +
  "About $4.80/h while listening.";

const HOTKEYS = { configured: true, permission: "granted", armed: true, bindings: { toggle: "F15" }, stored: { toggle: "F15" } };
const status = computed(() => ({
  detection_mode: "auto", muted: false, ptt_held: false, voice_muted: false, listening_mode: "adhd",
  hotkeys: HOTKEYS, realtime_agent: mode.value === "on" ? "mri" : "",
}) as unknown as DaemonStatus);
const meter = computed(() => mode.value === "off" ? null
  : { contextTokens: 23_400, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 });

const now = Date.now() / 1000;
const row = (id: number, fields: Partial<Utterance>) => ({
  id, detail: "", cost_usd: 0, agent: "mri", started_at: now - 100 + id * 8, updated_at: now - 100 + id * 8,
  committed_at: now - 100 + id * 8, text: "", status: "played", role: "claude", ...fields,
}) as Utterance;
const feed: Utterance[] = [
  row(1, { role: "user", status: "delivered — to real-time", live: true, text: "Jak idą testy modułu real-time?" }),
  row(2, { status: "played — real-time", live: true, speaker: "Real-time", voice: "lux", text: "Pytam reasoning model, chwilka." }),
  row(3, { status: "played — voiced by real-time", voice: "lux", text: "836 testów przechodzi, jeden pominięty. Moduł działa w demonie." }),
  row(4, { status: "played — real-time", live: true, speaker: "Real-time", voice: "lux", text: "Wszystkie testy przechodzą, moduł działa w demonie." }),
  row(5, { role: "user", status: "transcribing (live)…", live: true, text: "Super, to teraz zerknijmy na" }),
];

function toggle() { mode.value = mode.value === "off" ? "on" : "off"; closingIn.value = null; }
function park() { if (mode.value !== "off") mode.value = mode.value === "parked" ? "on" : "parked"; }
function closing() { closingIn.value = closingIn.value === null ? 42 : null; }
const switchLabel = computed(() => (mode.value === "parked" ? "Parked" : "On"));
</script>

<template>
  <div class="board">
    <header class="hdr"><HeaderVoiceControls :status="status" :offline="false" :level="mode === 'on' ? 0.45 : 0.3" /></header>
    <div class="frame">
      <div class="log">
        <div v-if="variant === 'C' && mode !== 'off'" class="banner">
          <span>⚡ Real-time {{ mode === 'parked' ? 'parked — answers wait here' : 'on — a fast voice model answers; the reasoning model works in the background' }}.</span>
          <span class="links"><a :title="EXPLANATION">Details</a><a @click="toggle">End</a></span>
        </div>
        <ConversationLog :utterances="feed" />
      </div>
      <aside class="rail">
        <section class="railbox">
          <!-- A: today's box with the new names -->
          <template v-if="variant === 'A'">
            <div class="railtitle">Real-time</div>
            <RealtimeToggle :here="mode !== 'off'" :parked="mode === 'parked'" :meter="meter" :closing-in="closingIn"
              :disabled="false" @start="mode = 'on'" @stop="toggle" @keep="closingIn = null" />
          </template>
          <!-- B: a switch like Focus | ADHD, the explanation under ⓘ -->
          <template v-else-if="variant === 'B'">
            <div class="railtitle split">
              <span>Real-time</span>
              <span class="title-actions">
                <span class="seg" role="group" aria-label="Real-time">
                  <button :class="{ on: mode === 'off' }" @click="mode = 'off'">Off</button>
                  <button :class="{ on: mode !== 'off' }" @click="mode = mode === 'off' ? 'on' : mode">{{ switchLabel }}</button>
                </span>
                <button class="info" :aria-pressed="popover" @click="popover = !popover">i</button>
              </span>
            </div>
            <div v-if="popover" class="popover">{{ EXPLANATION }}</div>
            <div class="slot">
              <p v-if="mode === 'off'" class="note">A fast voice model can front this conversation.</p>
              <p v-else-if="mode === 'parked'" class="note">Parked — answers wait here · <a @click="mode = 'on'">Resume</a></p>
              <template v-else>
                <p class="role" title="Real-time answers; the reasoning model works in the background">Reasoning model in background</p>
                <div v-if="closingIn !== null" class="closing"><span>Closes in 0:42 unless used</span><a @click="closingIn = null">Keep open</a></div>
                <div v-else class="meter"><div class="bar"><i /></div><div class="nums"><span>Context ≈ 23k / 128k</span><span>4.2 min · $0.34</span></div></div>
              </template>
            </div>
          </template>
          <!-- C: one short button; the banner over the conversation says the rest -->
          <template v-else>
            <div class="railtitle">Real-time</div>
            <button class="ctl short" :class="{ lit: mode === 'on' }" :title="EXPLANATION" @click="toggle">⚡ Real-time</button>
            <div class="slot">
              <div v-if="mode !== 'off' && closingIn !== null" class="closing"><span>Closes in 0:42 unless used</span><a @click="closingIn = null">Keep open</a></div>
              <div v-else-if="mode !== 'off'" class="meter"><div class="bar"><i /></div><div class="nums"><span>≈ 23k / 128k</span><span>4.2 min · $0.34</span></div></div>
            </div>
          </template>
        </section>
        <section class="sim">
          <span>Simulate:</span>
          <button @click="park">{{ mode === 'parked' ? 'back to this conversation' : 'select another conversation' }}</button>
          <button @click="closing">{{ closingIn === null ? 'last unused minute' : 'used again' }}</button>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.board { width: 980px; max-width: 100%; display: flex; flex-direction: column; gap: 12px; color: var(--ink); font: 13px/1.4 var(--sans); }
.frame { display: grid; grid-template-columns: 1fr 270px; gap: 16px; padding: 14px; border: 1px solid var(--line); border-radius: 12px; }
.log { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.banner { display: flex; justify-content: space-between; gap: 8px; padding: 8px 10px; color: var(--cyan); border: 1px solid var(--cyan); border-radius: 8px; background: color-mix(in srgb, var(--cyan) 8%, transparent); }
.links a { margin-left: 8px; color: var(--cyan); text-decoration: underline; white-space: nowrap; cursor: pointer; }
.rail { display: flex; flex-direction: column; gap: 10px; }
.railtitle.split { display: flex; justify-content: space-between; align-items: center; }
.title-actions { display: flex; align-items: center; gap: 6px; }
.seg { display: flex; }
.seg button { padding: 3px 9px; font: 600 11px var(--sans); color: var(--muted); background: var(--panel-solid); border: 1px solid var(--line-strong); cursor: pointer; }
.seg button.on { color: var(--ink); background: var(--surface-hover); border-color: var(--cyan); }
.seg button:first-child { border-radius: 6px 0 0 6px; } .seg button:last-child { margin-left: -1px; border-radius: 0 6px 6px 0; }
.info { width: 18px; height: 18px; padding: 0; font: 600 11px var(--sans); color: var(--cyan); background: none; border: 1px solid var(--cyan); border-radius: 50%; cursor: pointer; }
.popover { margin-top: 6px; padding: 8px 10px; font-size: 11px; background: var(--panel-solid); border: 1px solid var(--line-strong); border-radius: 8px; box-shadow: 0 6px 18px rgba(0, 0, 0, .35); }
.slot { height: 50px; margin-top: 8px; }
.note { margin: 0; font-size: 11px; color: var(--muted); }
.note a, .closing a { color: var(--cyan); text-decoration: underline; cursor: pointer; }
.role { margin: 0 0 6px; overflow: hidden; font-size: 11px; color: var(--cyan); white-space: nowrap; text-overflow: ellipsis; } /* one line: the slot is fixed */
.closing { display: flex; justify-content: space-between; gap: 8px; font-size: 11px; color: var(--amber); }
.bar { height: 4px; overflow: hidden; background: var(--line); border-radius: 2px; } .bar i { display: block; width: 18%; height: 100%; background: var(--cyan); }
.nums { display: flex; justify-content: space-between; gap: 6px; margin-top: 6px; font-size: 11px; color: var(--muted); }
.short { width: 100%; margin-top: 6px; color: var(--cyan); }
.short.lit { color: var(--ink); background: var(--surface-hover); border-color: var(--cyan); }
.sim { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 8px; font-size: 11px; color: var(--muted); border: 1px dashed var(--line-strong); border-radius: 8px; }
.sim button { padding: 3px 8px; font: 11px var(--sans); color: var(--ink); background: var(--panel-solid); border: 1px solid var(--line-strong); border-radius: 5px; cursor: pointer; }
</style>
