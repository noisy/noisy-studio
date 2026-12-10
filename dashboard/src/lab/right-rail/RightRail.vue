<script setup lang="ts">
/** Lab board (2026-12-10): the conversation's right rail reordered, as
 * Krzysztof asked - simulated with the real components and local state.
 * The rail stays inside the conversation tab (no layout change):
 *   1. Voice (unchanged, top)  2. Real-time  3. Tasks
 *   4. Settings (new): the audio controls you pick with "Choose…" - the
 *      picker the left column had until 5425282, moved here
 *   5. Turn history, always at the very bottom
 * and the rail's width is adjustable from its left edge, like the left
 * column (drag; double-click resets).
 *
 * Responsive by the rail's own width (container queries), three layouts:
 *   - full    >= 300 px: as above;
 *   - compact 220-299 px: a smaller portrait beside smaller actions;
 *     a narrower label column beside each setting;
 *   - minimal  < 220 px: portrait above the actions; Tasks and Settings
 *     fold to their title (click to open) and a setting's label sits above
 *     its control; turn history keeps its bar only.
 * Class names here avoid .ctlrow/.lbl: the .hud stylesheet already owns
 * them (an 82 px centred label), which broke the first version.
 * Today's rail is a fixed 218 px (180 px below a 1100 px window) - i.e.
 * minimal; the proposed default is 260 px (compact), draggable 180-460.
 * The presets below the board jump to each layout. Throwaway: the pick goes
 * into App's rail and this board is deleted. */
import { computed, ref } from "vue";
import ConversationLog from "../../components/ConversationLog.vue";
import RealtimeToggle from "../../components/RealtimeToggle.vue";
import TurnHistory from "../../components/TurnHistory.vue";
import VoicePersona from "../../components/VoicePersona.vue";
import { AUDIO_CONTROL_IDS, audioControls, type AudioControlId } from "../../components/audioControls";
import type { DaemonStatus, Utterance } from "../../types";

const RAIL_DEFAULT_PX = 260;
const RAIL_RANGE_PX = [180, 460] as const;
// The layouts' thresholds - the same numbers as the @container rules below.
const COMPACT_BELOW_PX = 300;
const MINIMAL_BELOW_PX = 220;
const PRESETS = [{ label: "Full", px: 340 }, { label: "Compact", px: 260 }, { label: "Minimal", px: 200 }];

const railWidth = ref(RAIL_DEFAULT_PX);
const layout = computed(() => railWidth.value < MINIMAL_BELOW_PX ? "minimal" : railWidth.value < COMPACT_BELOW_PX ? "compact" : "full");
const open = ref<Record<string, boolean>>({});
const folded = (section: string) => layout.value === "minimal" && !open.value[section];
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
      <aside class="convo-rail rail" :style="{ width: railWidth + 'px' }">
        <section class="railbox"><VoicePersona voice="lux" :character="{ voice: 'lux', speed: 1, humor: 20, honesty: 60, verbosity: 40, talkative: 40 } as any" /></section>
        <section class="railbox">
          <div class="railtitle">Real-time</div>
          <RealtimeToggle :here="live" :meter="live ? { contextTokens: 23_400, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 } : null"
            :disabled="false" @start="live = true" @stop="live = false" />
        </section>
        <section class="railbox">
          <div class="railtitle fold" @click="open.tasks = !open.tasks">Tasks <span v-if="layout === 'minimal'" class="count">2 {{ open.tasks ? '▾' : '▸' }}</span></div>
          <p v-if="!folded('tasks')" class="note">2 in progress · Review the rail layout · Real-time naming</p>
        </section>
        <section class="railbox settings">
          <div class="railtitle split"><span class="fold" @click="open.settings = !open.settings">Settings <span v-if="layout === 'minimal'" class="count">{{ shown.length }} {{ open.settings ? '▾' : '▸' }}</span></span><button v-if="!folded('settings')" class="choose" :aria-pressed="choosing" @click="choosing = !choosing">⚙ Choose…</button></div>
          <div v-if="choosing && !folded('settings')" class="chooser">
            <label v-for="c in controls" :key="c.id"><input type="checkbox" :checked="chosen.includes(c.id)" @change="toggleChosen(c.id)"> {{ c.label }}</label>
          </div>
          <div v-for="c in (folded('settings') ? [] : shown)" :key="c.id" class="setting">
            <span class="setting-name" :title="c.help">{{ c.label }}</span>
            <span v-if="c.buttons" class="setting-choices" role="group" :aria-label="c.label">
              <button v-for="o in c.options" :key="o.value" type="button" :aria-pressed="c.value === o.value" @click="change(c.id, o.value)">{{ o.label }}</button>
            </span>
            <select v-else class="setting-select" :value="c.value" :aria-label="c.label" @change="change(c.id, ($event.target as HTMLSelectElement).value)">
              <option v-for="o in c.options" :key="o.value" :value="o.value">{{ o.label }}</option>
            </select>
          </div>
          <p v-if="!shown.length && !folded('settings')" class="note">Nothing chosen - every control stays in Settings › Audio.</p>
        </section>
        <section class="railbox history">
          <div class="railtitle">Turn history</div>
          <TurnHistory :utterances="feed" />
        </section>
      </aside>
    </div>
    <div class="presets">
      <span>Rail {{ railWidth }} px · {{ layout }}</span>
      <button v-for="p in PRESETS" :key="p.label" :class="{ on: layout === p.label.toLowerCase() }" @click="railWidth = p.px">{{ p.label }}</button>
    </div>
  </div>
</template>

<style scoped>
.board { --setting-label: 84px; width: 1000px; max-width: 100%; color: var(--ink); font: 13px/1.4 var(--sans); }
.frame { display: grid; grid-template-columns: minmax(0, 1fr) 10px var(--rail); height: 820px; padding: 14px; border: 1px solid var(--line); border-radius: 12px; }
.log { min-width: 0; overflow-y: auto; padding-right: 10px; }
.resizer { display: flex; align-items: center; justify-content: center; cursor: col-resize; }
.resizer i { width: 2px; height: 56px; border-radius: 2px; background: var(--line-strong); }
.resizer:hover i { background: var(--cyan); }
.rail { display: flex; flex-direction: column; gap: 10px; min-height: 0; overflow-y: auto; padding-left: 10px; container: rail / inline-size; }
.history { margin-top: auto; } /* always at the very bottom */
.railtitle.split { display: flex; justify-content: space-between; align-items: center; }
.choose { padding: 0; font: 11px var(--sans); color: var(--cyan); background: none; border: 0; cursor: pointer; }
.chooser { display: grid; gap: 3px; margin: 6px 0; padding: 8px; font-size: 11px; background: var(--panel-solid); border: 1px solid var(--line-strong); border-radius: 8px; }
.setting { display: grid; grid-template-columns: var(--setting-label) minmax(0, 1fr); align-items: center; gap: 8px; padding: 6px 0; font-size: 12px; text-align: left; }
.setting-name { min-width: 0; color: var(--muted); line-height: 1.3; }
.setting-select { width: 100%; min-width: 0; min-height: 28px; padding: 4px 5px; font: 12px var(--sans); color: var(--ink); text-overflow: ellipsis; background: var(--panel-solid); border: 1px solid var(--line); border-radius: 4px; }
.setting-choices { display: flex; gap: 4px; min-width: 0; }
.setting-choices button { flex: 1; min-width: 0; min-height: 28px; padding: 4px 5px; font: 11px var(--sans); color: var(--ink); white-space: nowrap; background: var(--panel-solid); border: 1px solid var(--line); border-radius: 4px; cursor: pointer; }
.setting-choices button[aria-pressed="true"] { border-color: var(--cyan); background: color-mix(in srgb, var(--cyan) 12%, transparent); }
.note { margin: 0; font-size: 11px; color: var(--muted); }
.fold { cursor: pointer; }
.count { margin-left: 6px; font-size: 11px; font-weight: 600; color: var(--amber); }
.presets { display: flex; align-items: center; gap: 6px; margin-top: 10px; font-size: 12px; color: var(--muted); }
.presets button { padding: 3px 10px; font: 600 12px var(--sans); color: var(--muted); background: var(--panel-solid); border: 1px solid var(--line-strong); border-radius: 6px; cursor: pointer; }
.presets button.on { color: var(--ink); border-color: var(--cyan); background: var(--surface-hover); }

/* Compact: a smaller portrait beside smaller actions; a narrower label column. */
@container rail (max-width: 299px) {
  .rail :deep(.frame) { grid-template-columns: 64px minmax(0, 1fr); gap: 8px; }
  .rail :deep(.portrait) { zoom: calc(64 / 96); } /* the 96 px avatar at 64 px; resizing its img would crop the sprite sheet */
  .rail :deep(.mutebtn), .rail :deep(.character-button) { min-height: 30px; padding: 4px 8px; font-size: 12px; }
  .setting { --setting-label: 72px; }
}
/* Minimal: portrait above the actions; Tasks and Settings fold to titles. */
@container rail (max-width: 219px) {
  .rail :deep(.frame) { grid-template-columns: minmax(0, 1fr); }
  .rail :deep(.portrait) { zoom: calc(48 / 96); }
  .rail :deep(.identity-actions) { flex-direction: row; }
  .history :deep(.counts), .history :deep(.elapsed) { display: none; }
  .setting { grid-template-columns: minmax(0, 1fr); gap: 4px; }
}
</style>
