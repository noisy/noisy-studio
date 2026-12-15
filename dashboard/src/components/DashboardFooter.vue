<script setup lang="ts">
/** The dashboard's bottom line: what the service is set to, and in the corner
 * whether anything needs you. "Ready" unless you have to fix something; then
 * the corner names it and the middle says what to do, with a button to the
 * place. It goes away when the problem does, so there is nothing to clear. */
import { computed, ref } from "vue";
import { openProblems } from "../attention";
import { useSettingsNav } from "../composables/useSettingsNav";
import type { DaemonStatus } from "../types";
import ShowWidgetButton from "./ShowWidgetButton.vue";
import VersionBadge from "./VersionBadge.vue";

const props = defineProps<{ status: DaemonStatus | null; offline: boolean; devInstance?: boolean }>();

// Wide enough for the longest label, so the version beside it never moves.
const STATUS_SLOT_PX = 108;

const { openAt } = useSettingsNav();
// The last status says nothing about a service that is gone.
const problems = computed(() => (props.offline ? [] : openProblems(props.status?.attention)));
const picked = ref(0);
const index = computed(() => (picked.value < problems.value.length ? picked.value : 0));
const problem = computed(() => problems.value[index.value] ?? null);
const label = computed(() => (props.offline ? "Connection lost" : problem.value?.label ?? "Ready"));
const tone = computed(() => (props.offline ? "failed" : problem.value?.tone));
</script>

<template>
  <footer class="dashboard-footer" :style="{ '--status-slot': `${STATUS_SLOT_PX}px` }">
    <span>Service <b :class="offline ? 'bad' : 'ok'">{{ offline ? "OFFLINE" : "ONLINE" }}</b></span>
    <span>Recognition <b>{{ (status?.recognition_mode ?? status?.mode)?.toUpperCase() ?? "—" }}</b></span>
    <span>Language <b>{{ status?.language || "Auto" }}</b></span>
    <span>Queue <b>{{ status?.queued ?? "—" }}</b></span>
    <!-- Always here, empty or not: a problem never moves its neighbours. -->
    <div class="problem" role="status">
      <template v-if="problem">
        <span class="fix" :title="problem.fix">{{ problem.fix }}</span>
        <button v-if="problem.settings" type="button" class="go" @click="openAt(problem.settings.tab)">{{ problem.settings.button }}</button>
        <button
          v-if="problems.length > 1" type="button" class="go next"
          :aria-label="`Show the next problem (${index + 1} of ${problems.length})`"
          @click="picked = (index + 1) % problems.length"
        >{{ index + 1 }} of {{ problems.length }} ›</button>
      </template>
    </div>
    <!-- Right edge order: version second-from-corner, system status in the
         corner itself - also when a narrow window wraps the line. -->
    <div class="edge">
      <ShowWidgetButton />
      <VersionBadge :daemon-version="status?.version" :latest-version="status?.latest_version" :dev-instance="devInstance" />
      <span class="state" :class="tone">{{ label }}</span>
    </div>
  </footer>
</template>

<style scoped>
.problem { flex:1 1 280px; min-width:0; height:20px; display:flex; align-items:center; justify-content:flex-end; gap:8px; font-size:11px; }
.fix { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--ink); }
.go { flex:none; padding:2px 8px; font-size:11px; color:var(--cyan); background:transparent; border:1px solid var(--line-strong); border-radius:4px; }
.go:hover { color:var(--cyan-hi); background:var(--surface-hover); }
.go:focus-visible { outline:2px solid var(--cyan); outline-offset:1px; }
.next { color:var(--muted); border-color:transparent; padding-inline:4px; font-variant-numeric:tabular-nums; }
.edge { display:flex; align-items:center; gap:14px; margin-left:auto; }
.state { min-width:var(--status-slot); text-align:right; }
.state.failed { color:var(--red); }
.state.degraded { color:var(--waiting); }
</style>
