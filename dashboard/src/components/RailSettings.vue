<script setup lang="ts">
// The rail's Settings: the audio controls picked with "Choose…", for quick
// changes beside the conversation; every control stays in Settings › Audio.
// Lays itself out by its own width (container queries below):
//   - a label column beside each control, narrower below 279 px;
//   - below 199 px (the minimal rail) each label sits above its control and
//     the section folds to its title - click it to open.
import { computed, ref, useId } from "vue";
import type { DaemonStatus, InputDevice } from "../types";
import { audioControls, type AudioChange, type AudioControlId } from "./audioControls";
import { useRailControls } from "../composables/useRailControls";

const props = withDefaults(defineProps<{ status: DaemonStatus | null; devices?: InputDevice[]; cuesEnabled?: boolean }>(), { devices: () => [], cuesEnabled: true });
const emit = defineEmits<{ change: [change: AudioChange]; refreshDevices: [] }>();

// Geometry. The thresholds are literals in the container queries; CSS cannot read a variable there.
const LABEL_PX = 84;
const NARROW_LABEL_PX = 72;
const MAX_WIDTH_PX = 440; // the stacked layout gives the rail the window's width
const geometry = { "--label": `${LABEL_PX}px`, "--narrow-label": `${NARROW_LABEL_PX}px`, "--max-width": `${MAX_WIDTH_PX}px` };

// Shorter names where the full one would take three lines beside its control;
// the tooltip and the "Choose…" list keep the full name.
const SHORT_LABELS: Partial<Record<AudioControlId, string>> = { length: "Message limit", liveSilence: "Real-time silence", liveIdle: "Real-time idle", liveDelivery: "Reasoning model" };

const prefix = useId();
const { chosen, toggle } = useRailControls();
const choosing = ref(false);
const open = ref(false);
const controls = computed(() => audioControls(props.status, props.devices, props.cuesEnabled));
const shown = computed(() => controls.value.filter((c) => chosen.value.includes(c.id)));
type Control = (typeof controls.value)[number];
const hint = (c: Control) => `${c.label}: ${c.notice || (c.disabled ? "Used in Auto mode" : c.help)}`;
</script>

<template>
  <section class="railbox rail-settings" :class="{ open }" :style="geometry" aria-label="Settings">
    <div class="railtitle heading">
      <button class="fold" type="button" :aria-expanded="open" @click="open = !open">Settings<span class="count">{{ shown.length }} {{ open ? "▾" : "▸" }}</span></button>
      <button class="choose" type="button" :aria-pressed="choosing" title="Choose the controls shown here" @click="choosing = !choosing">⚙ Choose…</button>
    </div>
    <div class="body">
      <div v-if="choosing" class="chooser" role="group" aria-label="Controls shown here">
        <label v-for="c in controls" :key="c.id"><input type="checkbox" :checked="chosen.includes(c.id)" @change="toggle(c.id)"> {{ c.label }}</label>
      </div>
      <div v-for="c in shown" :key="c.id" class="setting" :title="hint(c)">
        <label :id="`${prefix}-${c.id}`" class="setting-name" :for="c.buttons ? undefined : `${prefix}-${c.id}-control`">{{ SHORT_LABELS[c.id] ?? c.label }}</label>
        <span v-if="c.buttons" class="setting-choices" role="group" :aria-labelledby="`${prefix}-${c.id}`">
          <button v-for="o in c.options" :key="o.value" type="button" :disabled="o.disabled || c.disabled" :aria-pressed="c.value === o.value"
            @click="emit('change', { id: c.id, value: o.value })">{{ o.label }}</button>
        </span>
        <select v-else :id="`${prefix}-${c.id}-control`" class="setting-select" :value="c.value" :disabled="c.disabled"
          @focus="c.id === 'microphone' && emit('refreshDevices')" @change="emit('change', { id: c.id, value: ($event.target as HTMLSelectElement).value })">
          <option v-for="o in c.options" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
        <p v-if="c.notice" class="setting-notice">{{ c.notice }}</p>
      </div>
      <p v-if="!shown.length" class="note">Nothing chosen - every control stays in Settings › Audio.</p>
    </div>
  </section>
</template>

<style scoped>
.rail-settings { container: rail-settings / inline-size; }
.heading { display:flex; align-items:center; justify-content:space-between; gap:8px; }
.fold { padding:0; border:0; background:none; color:inherit; font:inherit; cursor:default; }
.count { display:none; margin-left:6px; color:var(--cyan); }
.choose { padding:0; border:0; background:none; color:var(--cyan); font:12px var(--sans); white-space:nowrap; cursor:pointer; }
.choose[aria-pressed="true"] { text-decoration:underline; }
.body { max-width:var(--max-width); }
.chooser { display:grid; gap:4px; margin:0 0 6px; padding:8px; font-size:12px; border:1px solid var(--line); border-radius:6px; }
.chooser label { display:flex; align-items:center; gap:6px; min-width:0; }
.setting { display:grid; grid-template-columns:var(--label) minmax(0,1fr); align-items:center; gap:4px 8px; padding:6px 0; font-size:12px; }
.setting-name { min-width:0; color:var(--muted); line-height:1.3; }
.setting-select { width:100%; min-width:0; min-height:28px; padding:4px 5px; font:12px var(--sans); color:var(--ink); text-overflow:ellipsis; background:var(--panel-solid); border:1px solid var(--line); border-radius:4px; }
.setting-choices { display:flex; gap:4px; min-width:0; }
.setting-choices button { flex:1; min-width:0; min-height:28px; padding:4px 5px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font:11px var(--sans); color:var(--ink); background:var(--panel-solid); border:1px solid var(--line); border-radius:4px; cursor:pointer; }
.setting-choices button[aria-pressed="true"] { border-color:var(--cyan); background:color-mix(in srgb, var(--cyan) 12%, transparent); }
.setting :disabled { opacity:.5; cursor:default; }
.setting-notice { grid-column:1 / -1; margin:0; font-size:11px; line-height:1.4; color:var(--warning); }
.note { margin:0; font-size:12px; line-height:1.4; color:var(--muted); }
button:focus-visible, select:focus-visible, input:focus-visible { outline:2px solid var(--cyan); outline-offset:2px; }

/* The compact rail: a narrower label column. */
@container rail-settings (max-width: 278px) {
  .setting { grid-template-columns:var(--narrow-label) minmax(0,1fr); }
}
/* The minimal rail: labels above their controls; the section folds to its title. */
@container rail-settings (max-width: 198px) {
  .setting { grid-template-columns:minmax(0,1fr); }
  .fold { cursor:pointer; }
  .count { display:inline; }
  .rail-settings:not(.open) .body, .rail-settings:not(.open) .choose { display:none; }
}
</style>
