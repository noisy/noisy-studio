<script setup lang="ts">
/** Conversation-specific character settings with native keyboard controls. */
import { computed, ref } from "vue";
import type { Character } from "../types";
import TraitDial from "./TraitDial.vue";
import { traitWord } from "./characterMath";

const props = defineProps<{ character: Character }>();
const emit = defineEmits<{ change: [patch: Partial<Character>] }>();

type Trait = "humor" | "honesty" | "verbosity" | "talkative";

// Keep only the uncommitted drag here. On change the parent owns the
// pending patch, including rollback, regardless of unrelated snapshots.
const preview = ref<Partial<Character>>({});
const shown = computed<Character>(() => ({ ...props.character, ...preview.value }));

const TRAITS: { key: Trait; label: string; color: string }[] = [
  { key: "humor", label: "Humor", color: "var(--cyan)" },
  { key: "honesty", label: "Honesty", color: "var(--green)" },
  { key: "verbosity", label: "Verbosity", color: "var(--amber)" },
  { key: "talkative", label: "Talkative", color: "var(--violet)" },
];

const dials = computed(() =>
  TRAITS.map((t) => {
    const value = shown.value[t.key];
    return { ...t, value, word: traitWord(t.key, value) };
  }),
);

function setTrait(trait: Trait, value: number) {
  preview.value = { ...preview.value, [trait]: value };
}
function commitTrait(trait: Trait, value: number) {
  preview.value = {};
  emit("change", { [trait]: value });
}

const speedOf = (event: Event) => Number((event.target as HTMLInputElement).value);
function setSpeed(event: Event) {
  preview.value = { ...preview.value, speed: speedOf(event) };
}
function commitSpeed(event: Event) {
  preview.value = {};
  emit("change", { speed: speedOf(event) });
}
</script>

<template>
  <div @pointercancel="preview = {}">
    <div class="gauges">
      <TraitDial
        v-for="d in dials"
        :key="d.key"
        :value="d.value"
        :label="d.label"
        :word="d.word"
        :color="d.color"
        @input="setTrait(d.key, $event)"
        @commit="commitTrait(d.key, $event)"
      />
    </div>

    <label class="charline">
      <span class="speed-heading"><span>Speed</span><span class="sv">{{ shown.speed.toFixed(2) }}×</span></span>
      <input type="range" min="0.7" max="1.5" step="0.05" :value="shown.speed" aria-label="Speed" @input="setSpeed" @change="commitSpeed" />
      <span class="sr">0.70× — 1.50×</span>
    </label>
  </div>
</template>

<style scoped>
.gauges { display:grid; gap:16px; }
.charline { display:flex; flex-direction:column; gap:5px; margin-top:20px; font-size:12px; }
.speed-heading { display:flex; justify-content:space-between; gap:8px; }
.sv { color:var(--muted); font:11px var(--mono); }
input { width:100%; height:22px; }
.sr { color:var(--muted); font-size:11px; }
</style>
