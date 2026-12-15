<script setup lang="ts">
/** Settings › Audio › Key terms: words your speech is likely to hold -
 * names, jargon ("merge request", a product name) - that recognition should
 * prefer, one per line. Global for now (Krzysztof, 2026-12-11: maybe per
 * conversation later). The daemon keeps what Grok accepts and sends them
 * with every recognition, batch and live. */
import { computed, ref, watch } from "vue";
import { setSettings } from "../api/client";
import { useDaemonState } from "../composables/useDaemonState";

// Grok's limits; the daemon enforces the same (state.py).
const MAX_TERMS = 100;
const MAX_CHARS = 50;
const MAX_WIDTH = 680;

const { status, intents } = useDaemonState();
const saved = computed(() => status.value?.keyterms ?? []);
const text = ref(saved.value.join("\n"));
const dirty = ref(false);
const saving = computed(() => intents.hasPrefix("keyterms"));
const failed = ref(false);
// While you edit, a poll never rewrites the box (the same lesson as the sliders).
watch(saved, (terms) => { if (!dirty.value) text.value = terms.join("\n"); });

const lines = computed(() => text.value.split("\n").map((line) => line.trim()).filter(Boolean));
const tooLong = computed(() => lines.value.filter((term) => term.length > MAX_CHARS));
const repeated = computed(() => lines.value.filter((term, i) => lines.value.findIndex((t) => t.toLowerCase() === term.toLowerCase()) !== i));
const countLabel = computed(() => `${lines.value.length} of ${MAX_TERMS}`);

async function save() {
  const draft = text.value;
  let terms = lines.value;
  dirty.value = false;
  failed.value = false;
  const ok = await intents.run({
    key: "keyterms", label: "Key terms", policy: "queue", kind: "preference_error",
    preview: () => ({ keyterms: terms }),
    send: async () => {
      const result = await setSettings({ keyterms: terms });
      terms = result.keyterms ?? terms; // the daemon trims and deduplicates
    },
    confirms: s => JSON.stringify(s.keyterms) === JSON.stringify(terms),
    onFailure: () => {
      failed.value = true;
      if (!dirty.value) text.value = draft;
      dirty.value = true;
    },
  });
  if (ok && !dirty.value) text.value = saved.value.join("\n");
}
</script>

<template>
  <section class="key-terms" :style="{ '--key-terms-max-width': MAX_WIDTH + 'px' }" aria-labelledby="key-terms-title">
    <h3 id="key-terms-title">Key terms</h3>
    <p class="help">
      Words your speech is likely to hold - names, jargon - that recognition should prefer, one per line.
      For every conversation; up to {{ MAX_TERMS }}, each up to {{ MAX_CHARS }} characters. Grok recognition
      uses them, batch and live; the local engine ignores them.
    </p>
    <textarea v-model="text" rows="6" aria-label="Key terms, one per line" placeholder="merge request&#10;Kubernetes" @input="dirty = true; failed = false" />
    <div class="row">
      <span class="count" :class="{ over: lines.length > MAX_TERMS }">{{ countLabel }}</span>
      <button type="button" :disabled="!dirty" @click="save">{{ saving && !dirty ? "Saving…" : "Save" }}</button>
    </div>
    <p v-if="tooLong.length" class="notice">Over {{ MAX_CHARS }} characters, so not kept: {{ tooLong.join(", ") }}</p>
    <p v-if="repeated.length" class="notice">Already on the list, kept once: {{ repeated.join(", ") }}</p>
    <p v-if="lines.length > MAX_TERMS" class="notice">Only the first {{ MAX_TERMS }} are kept.</p>
    <p v-if="failed" class="problem" role="alert">Not saved - the voice service did not answer. Your list is kept; save it again.</p>
  </section>
</template>

<style scoped>
.key-terms { font-size:13px; color:var(--ink); width:100%; max-width:var(--key-terms-max-width); min-width:0; box-sizing:border-box; padding-top:14px; border-top:1px solid var(--line); }
h3 { font-size:15px; margin:0 0 6px; }
.help { margin:0 0 10px; font-size:12px; line-height:1.5; color:var(--muted); }
textarea { box-sizing:border-box; width:100%; padding:8px 10px; resize:vertical; font:12px/1.6 var(--mono); color:var(--ink); background:var(--panel-solid); border:1px solid var(--line); border-radius:6px; }
textarea::placeholder { color:var(--muted); }
.row { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:8px; }
.count { font-size:11px; color:var(--muted); }
.count.over { color:var(--waiting); }
button { min-height:28px; padding:4px 14px; font:12px var(--sans); color:var(--ink); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:6px; cursor:pointer; }
button:disabled { opacity:.5; cursor:default; }
.notice { margin:6px 0 0; font-size:12px; color:var(--waiting); }
.problem { margin:6px 0 0; font-size:12px; color:var(--red); }
textarea:focus-visible, button:focus-visible { outline:2px solid var(--cyan); outline-offset:2px; }
</style>
