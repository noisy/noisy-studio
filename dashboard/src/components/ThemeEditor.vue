<script setup lang="ts">
/** Settings › Appearance: the values a theme is made of, changed one at a
 *  time. A change applies at once; if it would make text unreadable it is
 *  refused - the control goes back and the reason shows - and a swatch or a
 *  bubble style that would be refused is greyed out before you try it. */
import { computed, ref } from "vue";
import { useTheme } from "../composables/useTheme";
import { BASE_IDS, BASES } from "../theme/bases";
import { errorsIn, type ThemeIssue } from "../theme/checks";
import { swatchesFor } from "../theme/presets";
import { edit as tryEdit } from "../theme/store";
import { BUBBLE_STYLES, MAX_STRENGTH, type BubbleStyle, type Side, type ThemeEdit } from "../theme/types";

const theme = useTheme();
const values = computed(() => theme.active.value);

const SIDES: { side: Side; label: string }[] = [
  { side: "you", label: "You" },
  { side: "agent", label: "The agent" },
];
const STYLE_LABELS: Record<BubbleStyle, { label: string; title: string }> = {
  tint: { label: "Tinted", title: "Your accent mixed into the bubble, as much as Strength says" },
  paper: { label: "Paper", title: "A light card with dark ink; Strength mixes the accent in" },
  solid: { label: "Solid", title: "Filled with the accent itself, ink chosen to read on it" },
};

/** The last change refused, until the next one applies, shown beside the
 *  block it was made in. */
const refused = ref<{ at: "base" | Side; issues: ThemeIssue[] } | null>(null);
const warnings = computed(() => theme.issues.value.filter((i) => i.level === "warning"));

function change(patch: ThemeEdit, control?: HTMLInputElement, restore?: string) {
  const outcome = theme.edit(patch);
  const at = patch.base ? "base" : patch.you ? "you" : "agent";
  refused.value = outcome.ok ? null : { at, issues: errorsIn(outcome.issues) };
  // A refused value must not stay in the control.
  if (!outcome.ok && control && restore !== undefined) control.value = restore;
}

/** Would this change be refused? Greys out a swatch before it is tried. */
const wouldRefuse = (patch: ThemeEdit) => !tryEdit(theme.state.value, patch).ok;

function swatches(side: Side) {
  const offered = swatchesFor(values.value.base);
  const current = values.value[side].accent;
  const list = offered.some((s) => s.hex === current) ? offered : [...offered, { id: "current", title: "This theme's own", hex: current }];
  return list.map((s) => ({ ...s, refused: s.hex !== current && wouldRefuse({ [side]: { accent: s.hex } }) }));
}

const percent = (n: number) => `${n}%`;
</script>

<template>
  <section class="theme-editor" aria-label="Change the theme">
    <h3>Change it</h3>
    <p class="hint">A change shows at once, here and in the widget. Built-in themes never change: yours becomes a Custom.</p>

    <fieldset class="block">
      <legend>Background</legend>
      <div class="bases" role="radiogroup" aria-label="Background">
        <button
          v-for="id in BASE_IDS" :key="id" type="button" role="radio" class="base"
          :class="{ on: values.base === id }" :aria-checked="values.base === id"
          :disabled="values.base !== id && wouldRefuse({ base: id })"
          @click="change({ base: id })"
        >
          <span class="chip" :style="{ background: BASES[id].bg0, borderColor: BASES[id].lineStrong }" aria-hidden="true"><i :style="{ background: BASES[id].panel }" /></span>
          {{ BASES[id].label }}
        </button>
      </div>
      <div v-if="refused?.at === 'base'" class="note refused" role="alert">
        <b>Not applied.</b>
        <span v-for="issue in refused.issues" :key="issue.code">{{ issue.message }}</span>
      </div>
    </fieldset>

    <fieldset v-for="{ side, label } in SIDES" :key="side" class="block">
      <legend>{{ label }}</legend>
      <div class="field-row">
        <span class="field-label" :id="`${side}-accent-label`">Accent</span>
        <div class="swatches" role="radiogroup" :aria-labelledby="`${side}-accent-label`">
          <button
            v-for="s in swatches(side)" :key="s.id" type="button" role="radio" class="swatch"
            :class="{ on: values[side].accent === s.hex }" :aria-checked="values[side].accent === s.hex"
            :aria-label="s.title" :disabled="s.refused"
            :title="s.refused ? `${s.title}: text would not read on this background` : s.title"
            :style="{ '--swatch': s.hex }" @click="change({ [side]: { accent: s.hex } })"
          />
          <label class="other" :title="'Any colour'">
            <span aria-hidden="true">Other…</span>
            <input
              type="color" :aria-label="`${label}: any accent colour`" :value="values[side].accent"
              @input="change({ [side]: { accent: ($event.target as HTMLInputElement).value } }, $event.target as HTMLInputElement, values[side].accent)"
            >
          </label>
        </div>
      </div>
      <div class="field-row">
        <span class="field-label" :id="`${side}-bubble-label`">Bubbles</span>
        <div class="segments" role="radiogroup" :aria-labelledby="`${side}-bubble-label`">
          <button
            v-for="style in BUBBLE_STYLES" :key="style" type="button" role="radio" class="segment"
            :class="{ on: values[side].bubble === style }" :aria-checked="values[side].bubble === style"
            :title="STYLE_LABELS[style].title"
            :disabled="values[side].bubble !== style && wouldRefuse({ [side]: { bubble: style } })"
            @click="change({ [side]: { bubble: style } })"
          >{{ STYLE_LABELS[style].label }}</button>
        </div>
      </div>
      <div class="field-row">
        <label class="field-label" :for="`${side}-strength`">Strength</label>
        <input
          :id="`${side}-strength`" type="range" class="strength" min="0" :max="MAX_STRENGTH" step="1"
          :value="values[side].strength" :disabled="values[side].bubble === 'solid'"
          @input="change({ [side]: { strength: Number(($event.target as HTMLInputElement).value) } }, $event.target as HTMLInputElement, String(values[side].strength))"
        >
        <output class="amount" :for="`${side}-strength`">{{ values[side].bubble === "solid" ? "full" : percent(values[side].strength) }}</output>
      </div>
      <div v-if="refused?.at === side" class="note refused" role="alert">
        <b>Not applied.</b>
        <span v-for="issue in refused.issues" :key="issue.code">{{ issue.message }}</span>
      </div>
    </fieldset>

    <div v-if="warnings.length" class="note warned" role="status">
      <span v-for="issue in warnings" :key="issue.code">{{ issue.message }}</span>
    </div>
  </section>
</template>

<style scoped>
.theme-editor { min-width:0; color:var(--ink); }
h3 { font-size:14px; font-weight:600; }
.hint { color:var(--muted); font-size:12px; margin:6px 0 12px; }
.block { border:0; border-top:1px solid var(--line); margin:0; padding:10px 0 8px; min-width:0; }
legend { float:left; width:100%; margin-bottom:8px; font-size:12px; font-weight:600; }
.bases { clear:both; display:flex; flex-wrap:wrap; gap:6px; }
.base { display:inline-flex; align-items:center; gap:6px; padding:4px 9px 4px 5px; font-size:11px; color:var(--ink); background:var(--bg1); border:1px solid var(--line); }
.base.on { border-color:var(--amber); box-shadow:inset 0 0 0 1px var(--amber); }
.chip { position:relative; width:18px; height:14px; border:1px solid; border-radius:4px; overflow:hidden; }
.chip i { position:absolute; right:0; bottom:0; width:9px; height:7px; border-top-left-radius:3px; }
.field-row { clear:both; display:grid; grid-template-columns:64px minmax(0, 1fr) auto; align-items:center; gap:8px; min-height:30px; }
.field-label { font-size:12px; color:var(--muted); }
.swatches, .segments { grid-column:2 / -1; display:flex; flex-wrap:wrap; align-items:center; gap:4px; min-width:0; }
.swatch { width:26px; height:26px; padding:2px; border:2px solid transparent; border-radius:7px; background:none; }
.swatch::after { content:""; display:block; width:100%; height:100%; border-radius:4px; background:var(--swatch); }
.swatch.on { border-color:var(--ink); }
/* Would be refused here: struck through, and its title says why. */
.swatch:disabled { opacity:.4; }
.swatch:disabled::after { background:linear-gradient(135deg, transparent 44%, var(--ink) 44%, var(--ink) 56%, transparent 56%), var(--swatch); }
.other { position:relative; display:inline-flex; align-items:center; height:24px; padding:0 8px; margin-left:4px; font-size:11px; color:var(--muted); border:1px solid var(--line); border-radius:6px; cursor:pointer; }
.other:hover, .other:focus-within { color:var(--cyan); border-color:var(--line-strong); }
.other input { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; }
.segment { padding:4px 10px; font-size:11px; color:var(--muted); background:var(--bg1); border:1px solid var(--line); }
.segment.on { color:var(--ink); border-color:var(--amber); box-shadow:inset 0 0 0 1px var(--amber); }
.strength { min-width:0; accent-color:var(--amber); }
.amount { min-width:34px; font-size:11px; color:var(--muted); font-variant-numeric:tabular-nums; text-align:right; }
.note { display:grid; gap:4px; margin-top:10px; padding:8px 10px; font-size:12px; color:var(--ink); border-radius:8px; }
.note.refused { border:1px solid var(--red); border-left-width:3px; background:color-mix(in srgb, var(--red) 8%, transparent); }
.note.refused b { color:var(--red); font-weight:600; }
.note.warned { border:1px solid color-mix(in srgb, var(--warning) 65%, transparent); border-left:3px solid var(--warning); background:color-mix(in srgb, var(--warning) 6%, transparent); }
</style>
