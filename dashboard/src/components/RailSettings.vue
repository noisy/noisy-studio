<script setup lang="ts">
// The rail's Audio settings: the audio controls picked with "Adjust", for
// quick changes beside the conversation; every control stays in Settings ›
// Audio, which the cog opens.
// Lays itself out by its own width (container queries below):
//   - a label column beside each control, narrower below 279 px;
//   - below 199 px (the minimal rail) each label sits above its control and
//     the section folds to its title - click it to open;
//   - below 176 px the title reads "Audio": open, "Audio settings ▾", Adjust
//     and the cog need 171 px on one line. Width alone picks the title, never
//     the fold, so a click does not change it.
import { computed, ref, useId } from "vue";
import type { DaemonStatus, InputDevice } from "../types";
import { audioControls, type AudioChange, type AudioControlId } from "./audioControls";
import { useRailControls } from "../composables/useRailControls";
import { useSettingsNav } from "../composables/useSettingsNav";

const props = withDefaults(defineProps<{ status: DaemonStatus | null; devices?: InputDevice[]; cuesEnabled?: boolean }>(), { devices: () => [], cuesEnabled: true });
const emit = defineEmits<{ change: [change: AudioChange]; refreshDevices: [] }>();

// Geometry. The thresholds are literals in the container queries; CSS cannot read a variable there.
const LABEL_PX = 84;
const NARROW_LABEL_PX = 72;
const MAX_WIDTH_PX = 440; // the stacked layout gives the rail the window's width
const geometry = { "--label": `${LABEL_PX}px`, "--narrow-label": `${NARROW_LABEL_PX}px`, "--max-width": `${MAX_WIDTH_PX}px` };

// Shorter names where the full one would take three lines beside its control;
// the tooltip and the "Adjust" list keep the full name.
const SHORT_LABELS: Partial<Record<AudioControlId, string>> = { length: "Message limit", liveSilence: "Real-time silence", liveIdle: "Real-time idle", liveDelivery: "Reasoning model" };

const prefix = useId();
const { chosen, toggle } = useRailControls();
const { openAt } = useSettingsNav();
const choosing = ref(false);
const open = ref(false);
const controls = computed(() => audioControls(props.status, props.devices, props.cuesEnabled));
const shown = computed(() => controls.value.filter((c) => chosen.value.includes(c.id)));
type Control = (typeof controls.value)[number];
const hint = (c: Control) => `${c.label}: ${c.notice || (c.disabled ? "Used in Auto mode" : c.help)}`;
</script>

<template>
  <section class="railbox rail-settings" :class="{ open }" :style="geometry" aria-label="Audio settings">
    <div class="railtitle heading">
      <button class="fold" type="button" :aria-expanded="open" @click="open = !open">Audio<span class="rest"> settings</span><span class="chevron" aria-hidden="true">{{ open ? "▾" : "▸" }}</span></button>
      <span class="actions">
        <button class="choose" type="button" :aria-pressed="choosing" title="Choose the controls shown here" @click="choosing = !choosing">Adjust</button>
        <button class="all" type="button" aria-label="Open Settings › Audio" title="All audio settings - Settings › Audio" @click="openAt('AUDIO')">
          <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
            <circle cx="12" cy="12" r="3" />
          </svg>
        </button>
      </span>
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
.fold { padding:0; border:0; background:none; color:inherit; font:inherit; white-space:nowrap; cursor:default; }
.chevron { display:none; margin-left:6px; color:var(--cyan); }
.actions { display:flex; align-items:center; gap:10px; }
.choose { padding:0; border:0; background:none; color:var(--cyan); font:12px var(--sans); white-space:nowrap; cursor:pointer; }
.choose[aria-pressed="true"] { text-decoration:underline; }
/* The cog: an outline icon, not the ⚙ character - that one renders as a
   coloured emoji on macOS. */
.all { display:inline-flex; padding:0; border:0; background:none; color:var(--muted); cursor:pointer; }
.all:hover { color:var(--cyan); }
.body { max-width:var(--max-width); }
.chooser { display:grid; gap:4px; margin:0 0 6px; padding:8px; font-size:12px; border:1px solid var(--line); border-radius:6px; }
.chooser label { display:flex; align-items:center; gap:6px; min-width:0; }
.setting { display:grid; grid-template-columns:var(--label) minmax(0,1fr); align-items:center; gap:4px 8px; padding:6px 0; font-size:12px; }
.setting-name { min-width:0; color:var(--muted); line-height:1.3; }
.setting-select { width:100%; min-width:0; min-height:28px; padding:4px 5px; font:12px var(--sans); color:var(--ink); text-overflow:ellipsis; background:var(--panel-solid); border:1px solid var(--line); border-radius:4px; }
/* Two options: equal buttons while both labels fit, else each as wide as its
   label ("Push to talk" in the compact rail). A label is never cut; a group
   too wide for one line would wrap rather than spill. */
.setting-choices { display:flex; flex-wrap:wrap; gap:4px; min-width:0; }
.setting-choices button { flex:1; min-width:max-content; min-height:28px; padding:4px 5px; white-space:nowrap; font:11px var(--sans); color:var(--ink); background:var(--panel-solid); border:1px solid var(--line); border-radius:4px; cursor:pointer; }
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
  .chevron { display:inline; }
  .rail-settings:not(.open) .body, .rail-settings:not(.open) .choose { display:none; }
}
/* Too narrow for the full title beside Adjust and the cog: "Audio". */
@container rail-settings (max-width: 175px) {
  .rest { display:none; }
}
</style>
