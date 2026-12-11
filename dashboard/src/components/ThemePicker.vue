<script setup lang="ts">
/** Settings › Appearance: which theme the app wears.
 *
 *  Built-in themes first (never modified), then yours. An unsaved Custom
 *  shows as its own card, dashed, with what it is based on, and the bar
 *  under the lists saves it (as a new theme, or over yours it came from) or
 *  discards it. Choosing another theme discards it too - the bar says so. */
import { computed, nextTick, ref } from "vue";
import { useTheme } from "../composables/useTheme";
import { MAX_NAME, type ThemeEntry } from "../theme/store";
import ThemeScope from "./ThemeScope.vue";

/** The card's preview frame: a strip of page with one bubble per side. */
const CARD_PREVIEW_PX = 54;

const theme = useTheme();
const builtIn = computed(() => theme.entries.value.filter((t) => t.builtIn));
const mine = computed(() => theme.entries.value.filter((t) => !t.builtIn));
const basis = computed(() => theme.selected.value);
const basisIsMine = computed(() => !basis.value.builtIn);

const isShowing = (t: ThemeEntry) => !theme.isCustom.value && t.id === basis.value.id;

/** One inline form at a time: naming the Custom, renaming, or confirming a delete. */
type Form = { kind: "save" } | { kind: "rename"; id: string } | { kind: "delete"; id: string } | null;
const form = ref<Form>(null);
const name = ref("");
const problem = ref<string | null>(null);
const nameInput = ref<HTMLInputElement | null>(null);

async function open(next: NonNullable<Form>) {
  form.value = next;
  problem.value = null;
  if (next.kind === "save") name.value = suggestedName();
  if (next.kind === "rename") name.value = mine.value.find((t) => t.id === next.id)?.name ?? "";
  await nextTick();
  nameInput.value?.select();
}
function close() { form.value = null; problem.value = null; }
const deleting = computed(() => (form.value?.kind === "delete" ? mine.value.find((t) => t.id === (form.value as { id: string }).id) ?? null : null));

function suggestedName() {
  for (let n = 1; ; n += 1) {
    const candidate = n === 1 ? `My ${basis.value.name}` : `My ${basis.value.name} ${n}`;
    if (!theme.nameProblem(candidate)) return candidate;
  }
}

function submitName() {
  if (form.value?.kind === "save") problem.value = theme.saveDraft(name.value);
  else if (form.value?.kind === "rename") problem.value = theme.rename(form.value.id, name.value);
  if (!problem.value) close();
}

function choose(id: string) {
  theme.select(id);
  if (form.value?.kind === "save") close();
}

function remove(id: string) {
  theme.remove(id);
  close();
}
</script>

<template>
  <section class="theme-picker" :style="{ '--card-preview': `${CARD_PREVIEW_PX}px` }">
    <h2>Theme</h2>
    <p class="intro">Each theme is a starting point. Change anything below and it becomes a Custom theme, which you can keep under a name.</p>

    <div class="group" role="radiogroup" aria-label="Built-in themes">
      <button
        v-for="t in builtIn" :key="t.id" type="button" role="radio" class="card"
        :class="{ on: isShowing(t), basis: theme.isCustom.value && t.id === basis.id }"
        :aria-checked="isShowing(t)" :title="t.idea" @click="choose(t.id)"
      >
        <ThemeScope :theme="t.values" class="frame" aria-hidden="true">
          <span class="pill you" /><span class="pill agent" />
        </ThemeScope>
        <span class="name">{{ t.name }}</span>
      </button>
    </div>

    <h3 v-if="mine.length || theme.isCustom.value">Yours</h3>
    <div v-if="mine.length || theme.isCustom.value" class="group" role="radiogroup" aria-label="Your themes">
      <div v-if="theme.isCustom.value" class="slot">
        <button type="button" role="radio" class="card on custom" aria-checked="true" :title="`Custom, based on ${basis.name}. Not saved.`">
          <ThemeScope :theme="theme.active.value" class="frame" aria-hidden="true">
            <span class="pill you" /><span class="pill agent" />
          </ThemeScope>
          <span class="name">Custom</span>
          <span class="sub">based on {{ basis.name }}</span>
        </button>
      </div>
      <div v-for="t in mine" :key="t.id" class="slot">
        <button
          type="button" role="radio" class="card"
          :class="{ on: isShowing(t), basis: theme.isCustom.value && t.id === basis.id }"
          :aria-checked="isShowing(t)" @click="choose(t.id)"
        >
          <ThemeScope :theme="t.values" class="frame" aria-hidden="true">
            <span class="pill you" /><span class="pill agent" />
          </ThemeScope>
          <span class="name">{{ t.name }}</span>
        </button>
        <span class="actions">
          <button type="button" class="link" @click="open({ kind: 'rename', id: t.id })">Rename</button>
          <button type="button" class="link" @click="open({ kind: 'delete', id: t.id })">Delete</button>
        </span>
      </div>
    </div>

    <div v-if="theme.isCustom.value && form?.kind !== 'save'" class="bar" role="group" aria-label="Unsaved Custom theme">
      <span class="what">Custom, based on <b>{{ basis.name }}</b>. Not saved: choosing another theme discards it.</span>
      <button type="button" class="act primary" @click="open({ kind: 'save' })">Save as new…</button>
      <button v-if="basisIsMine" type="button" class="act" @click="theme.overwriteSelected()">Save to “{{ basis.name }}”</button>
      <button type="button" class="act" @click="theme.discard()">Discard</button>
    </div>

    <form v-if="form?.kind === 'save' || form?.kind === 'rename'" class="bar" @submit.prevent="submitName">
      <label class="what" for="theme-name">{{ form.kind === "save" ? "Name the theme" : "New name" }}</label>
      <input
        id="theme-name" ref="nameInput" v-model="name" class="field" :maxlength="MAX_NAME + 10"
        :aria-invalid="!!problem" aria-describedby="theme-name-problem" @keydown.esc.prevent="close"
      >
      <button type="submit" class="act primary">{{ form.kind === "save" ? "Save" : "Rename" }}</button>
      <button type="button" class="act" @click="close">Cancel</button>
      <p v-if="problem" id="theme-name-problem" class="problem" role="alert">{{ problem }}</p>
    </form>

    <div v-if="deleting" class="bar" role="alertdialog" aria-label="Delete theme">
      <span class="what">Delete “{{ deleting.name }}”? This cannot be undone.</span>
      <button type="button" class="act danger" @click="remove(deleting.id)">Delete</button>
      <button type="button" class="act" @click="close">Keep</button>
    </div>
  </section>
</template>

<style scoped>
.theme-picker { min-width:0; color:var(--ink); }
h2 { font-size:16px; font-weight:600; }
h3 { font-size:12px; font-weight:600; color:var(--muted); margin:16px 0 8px; }
.intro { color:var(--muted); font-size:12px; margin:8px 0 14px; }
.group { display:grid; grid-template-columns:repeat(auto-fill, minmax(118px, 1fr)); gap:10px; }
.slot { display:grid; gap:4px; align-content:start; min-width:0; }
/* A card is the theme's own page with a bubble from each side on it. */
.card { display:grid; gap:6px; padding:6px 6px 8px; min-width:0; text-align:left; color:var(--ink); background:var(--bg1); border:1px solid var(--line); border-radius:10px; }
.card:hover { border-color:var(--line-strong); }
.card.on { border-color:var(--amber); box-shadow:inset 0 0 0 1px var(--amber); }
.card.custom { border-style:dashed; }
.card.basis { border-style:dashed; border-color:var(--line-strong); }
.frame { position:relative; height:var(--card-preview); border-radius:6px; border:1px solid var(--line); overflow:hidden; }
.pill { position:absolute; height:16px; border-radius:6px; border:1px solid; }
.pill.you { left:8px; top:8px; width:58%; background:var(--accent-surface); border-color:var(--accent-border); border-top-left-radius:2px; }
.pill.agent { right:8px; bottom:8px; width:58%; background:var(--agent-surface); border-color:var(--agent-border); border-top-right-radius:2px; }
.pill::before { content:""; position:absolute; left:6px; top:6px; width:14px; height:3px; border-radius:2px; }
.pill.you::before { background:var(--you-name); }
.pill.agent::before { background:var(--agent-name); }
.name { font-size:12px; font-weight:600; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.sub { margin-top:-4px; font-size:11px; color:var(--muted); min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.actions { display:flex; gap:10px; padding-left:4px; }
.link { padding:0; border:0; background:none; font-size:11px; color:var(--muted); }
.link:hover { color:var(--cyan); }
.bar { display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin-top:12px; padding:10px 12px; background:var(--bg1); border:1px dashed var(--line-strong); border-radius:10px; }
.what { flex:1 1 220px; font-size:12px; color:var(--muted); }
.what b { color:var(--ink); font-weight:600; }
.act { padding:6px 12px; font-size:12px; color:var(--ink); background:var(--panel); border:1px solid var(--line-strong); }
.act:hover { background:var(--surface-hover); }
.act.primary { color:var(--on-accent); background:var(--amber); border-color:var(--amber); }
.act.primary:hover { background:var(--accent-hover); }
.act.danger { color:var(--red); border-color:var(--red); }
.field { flex:1 1 180px; min-width:0; padding:6px 10px; font-size:12px; color:var(--ink); background:var(--panel); border:1px solid var(--line-strong); border-radius:6px; }
.problem { flex-basis:100%; margin:0; font-size:12px; color:var(--red); }
</style>
