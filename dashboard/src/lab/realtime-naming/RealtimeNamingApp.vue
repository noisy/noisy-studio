<script setup lang="ts">
/** Lab board (2026-12-10): real-time naming seen from the whole product -
 * the conversation list, the header, the conversation and its rail - built
 * from the real components on local state instead of the daemon. Click
 * another conversation and watch what the sessions do: the mic follows the
 * selected conversation, so its session listens and the others park (dim
 * bolt on their rows); a conversation without a session gives the mic back
 * to normal transcription. Switch A / B / C at the top to compare how the
 * mode is named and switched:
 * - A: "⚡ Start real-time" button, the explanation in its tooltip;
 * - B: "Real-time [Off | On]" switch with ⓘ, like Focus | ADHD;
 * - C: a short "⚡ Real-time" button and a banner above the conversation.
 * Throwaway: the pick goes into the real components; the board is deleted. */
import { computed, ref } from "vue";
import AgentTabs from "../../components/AgentTabs.vue";
import ConversationLog from "../../components/ConversationLog.vue";
import HeaderVoiceControls from "../../components/HeaderVoiceControls.vue";
import RealtimeToggle from "../../components/RealtimeToggle.vue";
import type { DaemonStatus, Utterance } from "../../types";

type Variant = "A" | "B" | "C";
const variant = ref<Variant>("B");

const AGENTS: Record<string, string> = { dash: "noisy-studio · dashboard", bugs: "Bug fixing", qa: "QA docs", bucky: "Bucky" };
const META = Object.fromEntries(Object.entries(AGENTS).map(([id, label], i) => [id, {
  label, online: true, activated_at: i, offline_since: null, shortcut: i + 1,
  project: id === "bucky" ? "bucky" : "noisy-studio", branch: id === "bugs" ? "fix/hold-release" : "main", waiting_since: null,
}]));

const selected = ref("dash");
/** Each conversation's session: listening ("on") or parked. Absent = none. */
const sessions = ref<Record<string, "on" | "parked">>({ dash: "on", bugs: "parked" });
const micSession = computed(() => Object.keys(sessions.value).find((a) => sessions.value[a] === "on") ?? "");
const parked = computed(() => Object.keys(sessions.value).filter((a) => sessions.value[a] === "parked"));
const here = computed(() => sessions.value[selected.value]);

function select(agent: string) {
  selected.value = agent;
  // The mic follows the selected conversation: its session listens, every other one parks.
  sessions.value = Object.fromEntries(Object.keys(sessions.value).map((a) => [a, a === agent ? "on" : "parked"]));
}
function start() { sessions.value = { ...Object.fromEntries(Object.keys(sessions.value).map((a) => [a, "parked"])), [selected.value]: "on" }; }
function stop() { const next = { ...sessions.value }; delete next[selected.value]; sessions.value = next; }

const EXPLANATION =
  "Real-time: a fast intermediate voice model fronts this conversation. It answers in about a second " +
  "from the conversation so far and hands anything that needs the code to the reasoning model, whose " +
  "answers it then speaks. It takes the microphone; other conversations in real-time wait parked. " +
  "About $4.80/h while listening.";
const popover = ref(false);

const HOTKEYS = { configured: true, permission: "granted", armed: true, bindings: { toggle: "F15" }, stored: { toggle: "F15" } };
const status = computed(() => ({
  detection_mode: "auto", muted: false, ptt_held: false, voice_muted: false, listening_mode: "adhd",
  hotkeys: HOTKEYS, realtime_agent: micSession.value,
}) as unknown as DaemonStatus);
const meter = { contextTokens: 23_400, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 };

const now = Date.now() / 1000;
let seq = 0;
const row = (agent: string, role: "user" | "claude", text: string, extra: Partial<Utterance> = {}) => {
  seq += 1;
  const at = now - 400 + seq * 20;
  return { id: seq, agent, role, text, status: role === "user" ? "delivered to Claude" : "played", detail: "", cost_usd: 0,
    started_at: at, updated_at: at, committed_at: at, voice: "lux", ...extra } as Utterance;
};
const live = (agent: string, role: "user" | "claude", text: string) => row(agent, role, text, role === "user"
  ? { live: true, status: "delivered — to real-time" }
  : { live: true, status: "played — real-time", speaker: "Real-time" });
const FEEDS: Record<string, Utterance[]> = {
  dash: [live("dash", "user", "Jak idą testy modułu real-time?"), live("dash", "claude", "Pytam reasoning model, chwilka."),
    row("dash", "claude", "836 testów przechodzi, jeden pominięty.", { status: "played — voiced by real-time" }),
    live("dash", "claude", "Wszystkie testy przechodzą, moduł działa w demonie.")],
  bugs: [live("bugs", "user", "Co z błędem przytrzymania klawisza?"), live("bugs", "claude", "Reasoning model sprawdza log, zaraz wrócę z odpowiedzią.")],
  qa: [row("qa", "user", "Zaktualizuj dokumentację QA."), row("qa", "claude", "Zrobione, dodałem sekcję o sesjach real-time.")],
  bucky: [row("bucky", "user", "Jak tam kafelki głosowe?"), row("bucky", "claude", "Trzy z pięciu gotowe.")],
};
const feed = computed(() => FEEDS[selected.value] ?? []);
</script>

<template>
  <div class="app">
    <nav class="variants" aria-label="Variant">
      <span>Variant:</span>
      <button v-for="v in (['A', 'B', 'C'] as Variant[])" :key="v" :class="{ on: variant === v }" @click="variant = v; popover = false">{{ v }}</button>
      <span class="hint">Click another conversation on the left to switch.</span>
    </nav>
    <header class="top">
      <div class="brand">noisy studio</div>
      <HeaderVoiceControls :status="status" :offline="false" :level="micSession ? 0.45 : 0.3" />
    </header>
    <div class="cols">
      <AgentTabs class="list" :agents="AGENTS" :meta="META" :active="selected" :viewed="selected" :speaking="[]"
        :live="micSession" :parked-live="parked" :closing-live="[]" :settled-open="false" @select="select" />
      <div class="convo">
        <div class="log">
          <div v-if="variant === 'C' && here" class="banner">
            <span>⚡ Real-time on — a fast voice model answers; the reasoning model works in the background.</span>
            <span class="links"><a :title="EXPLANATION">Details</a><a @click="stop">End</a></span>
          </div>
          <ConversationLog :utterances="feed" />
        </div>
        <aside class="rail">
          <section class="railbox">
            <template v-if="variant === 'A'">
              <div class="railtitle">Real-time</div>
              <RealtimeToggle :here="!!here" :parked="here === 'parked'" :meter="here ? meter : null" :disabled="false"
                @start="start" @stop="stop" />
            </template>
            <template v-else-if="variant === 'B'">
              <div class="railtitle split">
                <span>Real-time</span>
                <span class="title-actions">
                  <span class="seg"><button :class="{ on: !here }" @click="stop">Off</button><button :class="{ on: !!here }" @click="start">On</button></span>
                  <button class="info" :aria-pressed="popover" @click="popover = !popover">i</button>
                </span>
              </div>
              <div v-if="popover" class="popover">{{ EXPLANATION }}</div>
              <div class="slot">
                <p v-if="!here" class="note">A fast voice model can front this conversation.</p>
                <template v-else>
                  <p class="role" title="Real-time answers; the reasoning model works in the background">Reasoning model in background</p>
                  <div class="meter"><div class="bar"><i /></div><div class="nums"><span>Context ≈ 23k / 128k</span><span>4.2 min · $0.34</span></div></div>
                </template>
              </div>
            </template>
            <template v-else>
              <div class="railtitle">Real-time</div>
              <button class="ctl short" :class="{ lit: !!here }" :title="EXPLANATION" @click="here ? stop() : start()">⚡ Real-time</button>
              <div class="slot">
                <div v-if="here" class="meter"><div class="bar"><i /></div><div class="nums"><span>≈ 23k / 128k</span><span>4.2 min · $0.34</span></div></div>
              </div>
            </template>
          </section>
          <section class="railbox legend">
            <div class="railtitle">On the list</div>
            <p class="note">Bright bolt: the session that hears the mic. Dim bolt: a parked session - its answers wait until you come back.</p>
          </section>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
.app { width: 1240px; max-width: 100%; display: flex; flex-direction: column; gap: 12px; color: var(--ink); font: 13px/1.4 var(--sans); }
.variants { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }
.variants button { padding: 3px 12px; font: 600 12px var(--sans); color: var(--muted); background: var(--panel-solid); border: 1px solid var(--line-strong); border-radius: 6px; cursor: pointer; }
.variants button.on { color: var(--ink); border-color: var(--cyan); background: var(--surface-hover); }
.hint { margin-left: 10px; }
.top { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.brand { font: 700 15px var(--sans); letter-spacing: .02em; }
.cols { display: grid; grid-template-columns: 268px minmax(0, 1fr); gap: 20px; height: 640px; }
.list { min-height: 0; overflow-y: auto; }
.convo { display: grid; grid-template-columns: minmax(0, 1fr) 270px; gap: 16px; padding: 14px; min-height: 0; border: 1px solid var(--line); border-radius: 12px; }
.log { display: flex; flex-direction: column; gap: 10px; min-width: 0; overflow-y: auto; }
.banner { display: flex; justify-content: space-between; gap: 8px; padding: 8px 10px; color: var(--cyan); border: 1px solid var(--cyan); border-radius: 8px; background: color-mix(in srgb, var(--cyan) 8%, transparent); }
.links a { margin-left: 8px; color: var(--cyan); text-decoration: underline; white-space: nowrap; cursor: pointer; }
.rail { display: flex; flex-direction: column; gap: 10px; min-height: 0; }
.railtitle.split { display: flex; justify-content: space-between; align-items: center; }
.title-actions { display: flex; align-items: center; gap: 6px; flex-wrap: nowrap; }
.seg { display: flex; }
.seg button { padding: 3px 9px; font: 600 11px var(--sans); color: var(--muted); background: var(--panel-solid); border: 1px solid var(--line-strong); cursor: pointer; }
.seg button.on { color: var(--ink); background: var(--surface-hover); border-color: var(--cyan); }
.seg button:first-child { border-radius: 6px 0 0 6px; } .seg button:last-child { margin-left: -1px; border-radius: 0 6px 6px 0; }
.info { width: 18px; height: 18px; padding: 0; font: 600 11px var(--sans); color: var(--cyan); background: none; border: 1px solid var(--cyan); border-radius: 50%; cursor: pointer; }
.popover { margin-top: 6px; padding: 8px 10px; font-size: 11px; background: var(--panel-solid); border: 1px solid var(--line-strong); border-radius: 8px; box-shadow: 0 6px 18px rgba(0, 0, 0, .35); }
.slot { height: 50px; margin-top: 8px; }
.note { margin: 0; font-size: 11px; color: var(--muted); }
.role { margin: 0 0 6px; overflow: hidden; font-size: 11px; color: var(--cyan); white-space: nowrap; text-overflow: ellipsis; } /* one line: the slot is fixed */
.bar { height: 4px; overflow: hidden; background: var(--line); border-radius: 2px; } .bar i { display: block; width: 18%; height: 100%; background: var(--cyan); }
.nums { display: flex; justify-content: space-between; gap: 6px; margin-top: 6px; font-size: 11px; color: var(--muted); }
.short { width: 100%; margin-top: 6px; color: var(--cyan); }
.short.lit { color: var(--ink); background: var(--surface-hover); border-color: var(--cyan); }
</style>
