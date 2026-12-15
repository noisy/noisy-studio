<script setup lang="ts">
// The human status page (day 4): self-test sections the daemon runs on
// demand. Speech to text is a MATRIX - recordings down, pipelines across,
// compact PASS/FAIL chips in the cells. Detail (transcript + word diff)
// appears only where something is red: green needs no explanation.
import { computed, onMounted, ref } from "vue";

import { useIntentRequest } from "../composables/useIntents";
const command = useIntentRequest();
const loadError = ref("");

interface SpeechTest {
  file: string;
  seconds: number;
  expected: string;
}
interface RunResult {
  error?: string;
  actual?: string;
  expected?: string;
  ratio?: number;
  ok?: boolean;
  diff?: string;
  ms?: number;
}
type CellState = { running: boolean; queued?: boolean; result: RunResult | null };

const engine = ref("");
const tests = ref<SpeechTest[]>([]);
const cells = ref<Record<string, CellState>>({});
const PIPELINES = ["batch", "live"] as const;
// RUN ALL sends this many at once. Each run's time limit starts when it is
// sent, and the browser holds only about six requests per host - firing
// every run at once timed out the ones it held back, and starved /status.
const RUN_ALL_AT_ONCE = 3;

const key = (file: string, path: string) => `${file}|${path}`;

/** Word-level diff as render segments - the classic two-line format:
 *  the expected line marks deletions red, the actual line insertions green.
 *  Plain LCS over lowercased words; original casing is what gets shown. */
type Seg = { text: string; changed: boolean };
function diffLines(expected: string, actual: string): { exp: Seg[]; act: Seg[] } {
  const a = expected.split(/\s+/).filter(Boolean);
  const b = actual.split(/\s+/).filter(Boolean);
  const al = a.map((w) => w.toLowerCase());
  const bl = b.map((w) => w.toLowerCase());
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () =>
    new Array<number>(b.length + 1).fill(0),
  );
  for (let i = a.length - 1; i >= 0; i--)
    for (let j = b.length - 1; j >= 0; j--)
      lcs[i][j] = al[i] === bl[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
  const exp: Seg[] = [];
  const act: Seg[] = [];
  let i = 0, j = 0;
  while (i < a.length && j < b.length) {
    if (al[i] === bl[j]) { exp.push({ text: a[i++], changed: false }); act.push({ text: b[j++], changed: false }); }
    else if (lcs[i + 1][j] >= lcs[i][j + 1]) exp.push({ text: a[i++], changed: true });
    else act.push({ text: b[j++], changed: true });
  }
  while (i < a.length) exp.push({ text: a[i++], changed: true });
  while (j < b.length) act.push({ text: b[j++], changed: true });
  return { exp, act };
}
const cell = (file: string, path: string) => cells.value[key(file, path)];
// One RUN ALL at a time: a second batch would start its own workers and pass the limit.
const running = computed(() => Object.values(cells.value).some(c => c.running));

async function refresh() {
  try {
    const response = await fetch("/tests/speech");
    if (!response.ok) throw new Error();
    const data = await response.json();
    engine.value = data.engine ?? "";
    tests.value = data.tests ?? [];
    loadError.value = "";
  } catch {
    loadError.value = "Could not load recordings. Check the connection.";
  }
}
onMounted(refresh);

async function runOne(file: string, path: string) {
  cells.value[key(file, path)] = { running: true, result: null };
  let result: RunResult;
  try {
    result = await command(key(file, path), async () => {
      const response = await fetch("/tests/speech/run", {
        method: "POST",
        body: JSON.stringify({ file, path }),
      });
      if (!response.ok) throw new Error("Speech test refused. Check the connection.");
      return response.json();
    });
  } catch (error) {
    result = { error: error instanceof Error ? error.message : String(error) };
  }
  cells.value[key(file, path)] = { running: false, result };
}

/** All recordings, both pipelines, a few at a time. Every cell is claimed
 *  (queued) at the click, so a second RUN ALL cannot enqueue it twice. */
async function runAll() {
  const queue = tests.value.flatMap(t => PIPELINES.map(p => [t.file, p] as const))
    .filter(([file, p]) => !cell(file, p)?.running);
  for (const [file, p] of queue) cells.value[key(file, p)] = { running: true, queued: true, result: null };
  async function worker() {
    for (let next = queue.shift(); next; next = queue.shift()) await runOne(...next);
  }
  await Promise.all(Array.from({ length: RUN_ALL_AT_ONCE }, worker));
}

/** A row needs its detail block only when something on it went wrong. */
function failures(file: string) {
  return PIPELINES.map((p) => ({ pipe: p, r: cell(file, p)?.result }))
    .filter(({ r }) => r && (r.error || r.ok === false));
}

</script>

<template>
  <main class="status">
    <h1>STATUS</h1>

    <section>
      <header class="sec-head">
        <h2>Speech to text</h2>
        <span class="meta">{{ engine }} · {{ tests.length }} recordings</span>
        <button :disabled="!tests.length || running" @click="runAll">RUN ALL</button>
      </header>
      <p v-if="loadError" role="alert">{{ loadError }} <button @click="refresh">Retry</button></p>
      <p v-else-if="!tests.length" class="meta">
        No recordings archived yet - speak to the daemon first.
      </p>
      <table v-else>
        <thead>
          <tr>
            <th>recording</th>
            <th v-for="p in PIPELINES" :key="p" class="pipe-col">{{ p }}</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="t in tests" :key="t.file">
            <tr>
              <td>
                <span class="file">{{ t.file }}</span>
                <span class="meta"> · {{ t.seconds }}s</span>
              </td>
              <td v-for="p in PIPELINES" :key="p" class="pipe-col">
                <span v-if="cell(t.file, p)?.queued" class="meta">queued</span>
                <span v-else-if="cell(t.file, p)?.running" class="running">…</span>
                <template v-else-if="cell(t.file, p)?.result">
                  <span v-if="cell(t.file, p)!.result!.error" class="chip bad">✗ ERR</span>
                  <span v-else-if="cell(t.file, p)!.result!.ok === false" class="chip bad">
                    ✗ {{ cell(t.file, p)!.result!.ratio!.toFixed(2) }}
                  </span>
                  <span v-else-if="cell(t.file, p)!.result!.ok" class="chip ok">✓</span>
                  <span v-else class="chip ok">✓</span>
                </template>
                <span v-else class="meta">-</span>
              </td>
            </tr>
            <tr v-if="failures(t.file).length" class="detail-row">
              <td colspan="3">
                <div v-for="f in failures(t.file)" :key="f.pipe" class="fail-detail">
                  <span class="pipe">{{ f.pipe }}</span>
                  <template v-if="f.r!.error">{{ f.r!.error }}</template>
                  <div v-else class="difflines">
                    <div class="line del">
                      <span class="sign">-</span>
                      <span v-for="(seg, n) in diffLines(f.r!.expected ?? t.expected, f.r!.actual ?? '').exp"
                        :key="n" :class="{ hl: seg.changed }">{{ seg.text }}&nbsp;</span>
                    </div>
                    <div class="line ins">
                      <span class="sign">+</span>
                      <span v-for="(seg, n) in diffLines(f.r!.expected ?? t.expected, f.r!.actual ?? '').act"
                        :key="n" :class="{ hl: seg.changed }">{{ seg.text }}&nbsp;</span>
                    </div>
                  </div>
                </div>
              </td>
            </tr>
          </template>
        </tbody>
      </table>
    </section>
  </main>
</template>

<style scoped>
.status {
  max-width: 900px; margin: 0 auto; padding: 24px;
  font-family: var(--sans);
  height: 100vh; overflow-y: auto; box-sizing: border-box;
}
h1 { font-size: 16px; letter-spacing: normal; color: var(--cyan); }
h2 { font-size: 14px; letter-spacing: normal; margin: 0; }
.sec-head { display: flex; gap: 14px; align-items: center; border-bottom: 1.5px solid var(--line-strong); padding-bottom: 8px; margin-bottom: 12px; }
.sec-head button { margin-left: auto; }
button { background: var(--bg1); color: var(--cyan); border: 1px solid var(--line-strong); font: inherit; padding: 8px 20px; cursor: pointer; letter-spacing: normal; }
button:disabled { opacity: 0.4; }
.meta { color: var(--muted); font-size: 11px; }
table { border-collapse: collapse; width: 100%; }
td, th { border-bottom: 1px solid var(--line); padding: 6px 8px; text-align: left; font-size: 12px; overflow-wrap: anywhere; }
table { table-layout: fixed; }
th { color: var(--muted); font-weight: normal; letter-spacing: normal; font-size: 11px; }
.pipe-col { width: 90px; }
.chip { font-size: 11px; letter-spacing: normal; padding: 2px 7px; border: 1px solid; }
.chip.ok { color: var(--green, #6dff9e); border-color: color-mix(in srgb, var(--green) 40%, transparent); }
.chip.bad { color: var(--red, #ff5f6b); border-color: color-mix(in srgb, var(--red) 50%, transparent); }
.chip.none { color: var(--muted); border-color: var(--line); }
.running { color: var(--amber, #ffb84d); animation: none; }
@keyframes pulse { 50% { opacity: 0.4; } }
.detail-row td { background: color-mix(in srgb, var(--red) 5%, transparent); }
.fail-detail { display: grid; grid-template-columns: 52px minmax(0, 1fr); gap: 2px 10px; padding: 4px 0; }
.pipe { color: var(--muted); font-size: 11px; letter-spacing: normal; }
.difflines { font-size: 11.5px; display: grid; gap: 2px; min-width: 0; }
.line { padding: 2px 6px; overflow-wrap: anywhere; white-space: normal; }
.line .sign { display: inline-block; width: 14px; color: var(--muted); }
.line.del { background: color-mix(in srgb, var(--red) 7%, transparent); }
.line.ins { background: color-mix(in srgb, var(--green) 6%, transparent); }
.line.del .hl { color: var(--red, #ff5f6b); background: color-mix(in srgb, var(--red) 18%, transparent); }
.line.ins .hl { color: var(--green, #6dff9e); background: color-mix(in srgb, var(--green) 16%, transparent); }
</style>
