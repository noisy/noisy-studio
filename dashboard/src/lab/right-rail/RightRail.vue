<script setup lang="ts">
/** Lab board (2026-12-10): the conversation's right rail reordered, as
 * Krzysztof asked - simulated with the real components and local state.
 * The rail stays inside the conversation tab (no layout change):
 *   1. Voice (unchanged, top)  2. Real-time  3. Tasks
 *   4. Settings (new): the audio controls you pick with "Choose…" - the
 *      picker the left column had until 5425282, moved here
 *   5. Turn history, always at the very bottom
 * and the rail's width is adjustable from its left edge, like the left
 * column (drag; double-click resets). Throwaway: the pick goes into App's
 * rail and this board is deleted. */
import { computed, ref } from "vue";
import ConversationLog from "../../components/ConversationLog.vue";
import RealtimeToggle from "../../components/RealtimeToggle.vue";
import TurnHistory from "../../components/TurnHistory.vue";
import VoicePersona from "../../components/VoicePersona.vue";
import { AUDIO_CONTROL_IDS, audioControls, type AudioControlId } from "../../components/audioControls";
import type { DaemonStatus, Utterance } from "../../types";

const RAIL_DEFAULT_PX = 320;
const RAIL_RANGE_PX = [220, 460] as const;

const railWidth = ref(RAIL_DEFAULT_PX);
function startDrag(event: PointerEvent) {
  const handle = event.currentTarget as HTMLElement;
  const startX = event.clientX;
  const startWidth = railWidth.value;
  handle.setPointerCapture(event.pointerId);
  const move = (e: PointerEvent) => {
    railWidth.value = Math.min(RAIL_RANGE_PX[1], Math.max(RAIL_RANGE_PX[0], startWidth - (e.clientX - startX)));
  };
  const stop = () => { handle.removeEventListener("pointermove", move); handle.removeEventListener("pointerup", stop); };
  handle.addEventListener("pointermove", move);
  handle.addEventListener("pointerup", stop);
}

const status = ref({
  detection_mode: "auto", end_silence_ms: 4000, input_device: "Jabra Link 380", language: "pl", mic_sensitivity: 50,
  smart_turn: 0, tts_mode: "batch", mode: "live", max_utterance_ms: 600000, realtime_idle_minutes: 10, realtime_delivery: "off",
} as unknown as DaemonStatus);
const devices = [{ name: "Jabra Link 380", default: true }, { name: "MacBook Pro Microphone", default: false }];
const controls = computed(() => audioControls(status.value, devices, true));
const KEYS: Partial<Record<AudioControlId, string>> = {
  microphone: "input_device", language: "language", turn: "detection_mode", agent: "tts_mode", recognition: "mode",
  length: "max_utterance_ms", silence: "end_silence_ms", sensitivity: "mic_sensitivity", smart: "smart_turn",
  liveIdle: "realtime_idle_minutes", liveDelivery: "realtime_delivery",
};
const chosen = ref<AudioControlId[]>(["turn", "silence", "microphone"]);
const choosing = ref(false);
const shown = computed(() => controls.value.filter((c) => chosen.value.includes(c.id)));
function change(id: AudioControlId, value: string) {
  const key = KEYS[id];
  if (key) status.value = { ...status.value, [key]: /^\d+(\.\d+)?$/.test(value) ? Number(value) : value } as DaemonStatus;
}
function toggleChosen(id: AudioControlId) {
  chosen.value = chosen.value.includes(id) ? chosen.value.filter((c) => c !== id) : [...chosen.value, id];
}

const live = ref(false);
const now = Date.now() / 1000;
const row = (id: number, role: "user" | "claude", text: string) => ({
  id, role, text, status: role === "user" ? "delivered to Claude" : "played", detail: "", cost_usd: 0, agent: "mri",
  started_at: now - 600 + id * 50, updated_at: now - 600 + id * 50, committed_at: now - 600 + id * 50, voice: "lux",
}) as Utterance;
const feed: Utterance[] = [
  row(1, "user", "Jak idą testy modułu real-time?"),
  row(2, "claude", "836 testów przechodzi, jeden pominięty."),
  row(3, "user", "Dobra, to teraz prawy panel."),
  row(4, "claude", "Głos na górze, potem real-time i zadania, ustawienia nad historią tur, historia na samym dole."),
];
</script>

<template>
  <div class="board" :style="{ '--rail': railWidth + 'px' }">
    <div class="frame">
      <div class="log"><ConversationLog :utterances="feed" /></div>
      <div class="resizer" role="separator" aria-label="Resize the rail" title="Drag to resize the rail; double-click resets"
        @pointerdown="startDrag" @dblclick="railWidth = RAIL_DEFAULT_PX"><i /></div>
      <aside class="convo-rail rail">
        <section class="railbox"><VoicePersona voice="lux" :character="{ voice: 'lux', speed: 1, humor: 20, honesty: 60, verbosity: 40, talkative: 40 } as any" /></section>
        <section class="railbox">
          <div class="railtitle">Real-time</div>
          <RealtimeToggle :here="live" :meter="live ? { contextTokens: 23_400, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 } : null"
            :disabled="false" @start="live = true" @stop="live = false" />
        </section>
        <section class="railbox">
          <div class="railtitle">Tasks</div>
          <p class="note">2 in progress · Review the rail layout · Real-time naming</p>
        </section>
        <section class="railbox settings">
          <div class="railtitle split"><span>Settings</span><button class="choose" :aria-pressed="choosing" @click="choosing = !choosing">⚙ Choose…</button></div>
          <div v-if="choosing" class="chooser">
            <label v-for="c in controls" :key="c.id"><input type="checkbox" :checked="chosen.includes(c.id)" @change="toggleChosen(c.id)"> {{ c.label }}</label>
          </div>
          <div v-for="c in shown" :key="c.id" class="ctlrow">
            <span class="lbl" :title="c.help">{{ c.label }}</span>
            <span v-if="c.buttons" class="seg">
              <button v-for="o in c.options" :key="o.value" :class="{ on: c.value === o.value }" @click="change(c.id, o.value)">{{ o.label }}</button>
            </span>
            <select v-else :value="c.value" @change="change(c.id, ($event.target as HTMLSelectElement).value)">
              <option v-for="o in c.options" :key="o.value" :value="o.value">{{ o.label }}</option>
            </select>
          </div>
          <p v-if="!shown.length" class="note">Nothing chosen - every control stays in Settings › Audio.</p>
        </section>
        <section class="railbox history">
          <div class="railtitle">Turn history</div>
          <TurnHistory :utterances="feed" />
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.board { width: 1000px; max-width: 100%; color: var(--ink); font: 13px/1.4 var(--sans); }
.frame { display: grid; grid-template-columns: minmax(0, 1fr) 10px var(--rail); height: 820px; padding: 14px; border: 1px solid var(--line); border-radius: 12px; }
.log { min-width: 0; overflow-y: auto; padding-right: 10px; }
.resizer { display: flex; align-items: center; justify-content: center; cursor: col-resize; }
.resizer i { width: 2px; height: 56px; border-radius: 2px; background: var(--line-strong); }
.resizer:hover i { background: var(--cyan); }
.rail { display: flex; flex-direction: column; gap: 10px; min-height: 0; overflow-y: auto; padding-left: 10px; }
.history { margin-top: auto; } /* always at the very bottom */
.railtitle.split { display: flex; justify-content: space-between; align-items: center; }
.choose { padding: 0; font: 11px var(--sans); color: var(--cyan); background: none; border: 0; cursor: pointer; }
.chooser { display: grid; gap: 3px; margin: 6px 0; padding: 8px; font-size: 11px; background: var(--panel-solid); border: 1px solid var(--line-strong); border-radius: 8px; }
.ctlrow { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 5px 0; border-top: 1px solid var(--line); font-size: 12px; }
.ctlrow:first-of-type { border-top: 0; }
.lbl { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: var(--muted); }
select { max-width: 55%; font: 12px var(--sans); color: var(--ink); background: var(--panel-solid); border: 1px solid var(--line); border-radius: 4px; }
.seg { display: flex; flex: none; }
.seg button { padding: 2px 7px; font: 600 11px var(--sans); color: var(--muted); background: var(--panel-solid); border: 1px solid var(--line-strong); cursor: pointer; }
.seg button.on { color: var(--ink); background: var(--surface-hover); border-color: var(--cyan); }
.seg button:first-child { border-radius: 5px 0 0 5px; } .seg button:last-child { margin-left: -1px; border-radius: 0 5px 5px 0; }
.note { margin: 0; font-size: 11px; color: var(--muted); }
</style>
