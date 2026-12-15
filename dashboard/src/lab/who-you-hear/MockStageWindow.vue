<script setup lang="ts">
// Lab/WhoYouHear, variant D (the hybrid): Focus | Stage | ADHD in the
// header, A's "On stage" section on top of the list, C's badges in the
// header. Opening a conversation moves the mic there, never onto the stage.
// Local state only (model.ts), not wired into the app. E1-E4 pass a
// `placement` (the members on the middle segment) and a `name` (names.ts).
import { computed, ref } from "vue";
import { projectHue } from "../../components/tabDetails";
import MockPane from "./MockPane.vue";
import MockRow from "./MockRow.vue";
import MockSegmentHeader, { type Placement } from "./MockSegmentHeader.vue";
import MockStageHeader from "./MockStageHeader.vue";
import type { RowView } from "./rowView";
import { CONVERSATIONS, PROJECTS, stageWorld } from "./fixtures";
import { bringOnStage, heardBecause, hears, inLine, leaveStage, newMessage, nextClip, openConversation, setMode, type HeardBecause, type Mode } from "./model";
import { STAGE, leaveTitle, type ModeName } from "./names";

const props = withDefaults(
  defineProps<{ width?: number; rail?: number; badges?: number; stage?: string[]; mode?: Mode; open?: string; placement?: Placement; name?: ModeName }>(),
  { width: 880, rail: 268, badges: 5, stage: () => ["release", "limits"], mode: "stage", open: undefined, placement: undefined, name: () => STAGE },
);

// Geometry: the AgentTabs GRID, so rows line up with the real list.
const GRID = { padX: 8, lead: 16, gap: 8, meta: 32, row: 48, head: 24, groupGap: 16 };
const gridVars = Object.fromEntries(Object.entries(GRID).map(([key, px]) => [`--${key}`, `${px}px`]));

const start = () => stageWorld({ stage: props.stage, mode: props.mode, open: props.open });
const world = ref(start());
const dragging = ref<{ id: string; from: "stage" | "list" } | null>(null);
const dropOn = ref<"stage" | "list" | null>(null);
let messages = 0;

const conv = (id: string) => CONVERSATIONS.find((c) => c.id === id)!;
const live = computed(() => world.value.mode === "stage");
const isMuted = (id: string) => world.value.muted.includes(id);

const open = (id: string) => { world.value = openConversation(world.value, id); };
const bring = (id: string) => { world.value = bringOnStage(world.value, id); };
const leave = (id: string) => { world.value = leaveStage(world.value, id); };
const pickMode = (mode: Mode) => { world.value = setMode(world.value, mode); };

// The one status glyph: hand-mute > speaking > up next > parked count >
// heard (Focus and Stage; in ADHD everyone is). Red only for a hand mute.
const WHY = computed<Record<Exclude<HeardBecause, null>, string>>(() => ({
  mic: `You hear it: the mic is here, not ${props.name.on}`,
  stage: `You hear it: ${props.name.on}`,
  "mic+stage": `You hear it: ${props.name.on}, and the mic is here`,
  everyone: "You hear it: ADHD",
}));
function glyph(id: string): RowView["glyph"] {
  const w = world.value;
  const parked = w.waiting[id] ?? 0;
  if (isMuted(id)) return parked ? { kind: "mutecount", n: parked, title: `Muted · ${parked} held back` } : { kind: "mutespk", title: "Muted" };
  if (w.playing?.from === id) return { kind: "eq", title: "Speaking" };
  if (inLine(w, id)) return { kind: "next", title: `Up next · ${inLine(w, id)} in line` };
  if (parked) return { kind: "count", n: parked, title: `${parked} waiting for you` };
  const why = heardBecause(w, id);
  if (why && why !== "everyone") return { kind: "heard", title: WHY.value[why] };
  return { kind: "none", title: why ? WHY.value[why] : "Ready" };
}

function view(id: string, inStage: boolean): RowView {
  const w = world.value;
  const c = conv(id);
  const stageable = live.value && !isMuted(id);
  return {
    conv: c,
    glyph: glyph(id),
    mic: id === w.mic,
    viewing: id === w.mic, // the mic follows the open conversation
    quiet: !hears(w, id),
    waited: (w.waiting[id] ?? 0) && !isMuted(id) && !hears(w, id) ? c.waited : "",
    leadToggle: null,
    actions: !stageable ? [] : inStage
      ? [{ id: "leave", label: props.name.remove, title: leaveTitle(props.name, id === w.mic) }]
      : [{ id: "bring", label: props.name.add, title: "Hear it too, wherever the mic is" }],
    badge: inStage,
    draggable: stageable,
    talkHere: false,
  };
}
const onAction = (id: string, action: string) => (action === "bring" ? bring(id) : leave(id));

// The list: the stage on top (Stage mode only, empty or not - it is the
// drop target), then the projects without the rows on stage.
const stageRows = computed(() => (live.value ? world.value.stage : []));
const groups = computed(() => PROJECTS.map((project) => {
  const rows = CONVERSATIONS.filter((c) => c.project === project && !stageRows.value.includes(c.id)).map((c) => c.id);
  const waiting = rows.filter((id) => !isMuted(id)).reduce((sum, id) => sum + (world.value.waiting[id] ?? 0), 0);
  return { project, rows, waiting };
}));

// Drag: a row from its project onto the stage brings it on; a stage row
// dropped back on the projects takes it off.
function onDragOver(event: DragEvent, target: "stage" | "list") {
  const from = dragging.value?.from;
  if (!from || from === target) return;
  event.preventDefault();
  dropOn.value = target;
}
function onDrop(target: "stage" | "list") {
  const drag = dragging.value;
  dragging.value = null;
  dropOn.value = null;
  if (!drag || drag.from === target) return;
  if (target === "stage") bring(drag.id);
  else leave(drag.id);
}
const endDrag = () => { dragging.value = null; dropOn.value = null; };

// Demo controls (story chrome, not UI).
function newMessageSomewhere() {
  const ids = CONVERSATIONS.map((c) => c.id);
  messages += 1;
  world.value = newMessage(world.value, ids[(messages * 3) % ids.length]);
}
const reset = () => { world.value = start(); messages = 0; };
const playingLine = computed(() => {
  const w = world.value;
  const now = w.playing ? conv(w.playing.from).label : "nothing";
  const then = w.queue.map((clip) => conv(clip.from).label);
  return `Playing: ${now}${then.length ? ` · then ${then.join(", ")}` : ""}`;
});
</script>

<template>
  <div class="dwin" :style="{ ...gridVars, width: `${width}px`, '--railw': `${rail}px` }">
    <div class="dtop">
      <MockSegmentHeader v-if="placement" :world="world" :placement="placement" :name="name" :slots="badges" @mode="pickMode" @add="bring" @remove="leave" />
      <MockStageHeader v-else :world="world" :badges="badges" @mode="pickMode" @add="bring" @remove="leave" />
    </div>

    <div class="dbody">
      <nav class="dlist" aria-label="Conversations">
        <section
          v-if="live" class="stage" :class="{ drop: dropOn === 'stage' }" :aria-label="name.heading"
          @dragover="onDragOver($event, 'stage')" @dragleave="dropOn = null" @drop.prevent="onDrop('stage')"
        >
          <div class="head">
            <span class="lead">
              <svg class="spk" viewBox="0 0 14 14" aria-hidden="true">
                <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" fill="currentColor" />
                <path d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
              </svg>
            </span>
            <span>{{ name.heading }}</span>
            <span class="meta">{{ stageRows.length || '' }}</span>
          </div>
          <MockRow
            v-for="id in stageRows" :key="id" :row="view(id, true)"
            @select="open(id)" @talk="open(id)" @action="(a) => onAction(id, a)"
            @dragstart="dragging = { id, from: 'stage' }" @dragend="endDrag"
          />
          <p v-if="!stageRows.length" class="stage-empty">Drop a conversation here</p>
        </section>

        <div
          class="projects" :class="{ drop: dropOn === 'list' }"
          @dragover="onDragOver($event, 'list')" @dragleave="dropOn = null" @drop.prevent="onDrop('list')"
        >
          <template v-for="group in groups" :key="group.project">
            <div class="head project-head">
              <span class="lead"><span class="badge" :style="{ '--hue': projectHue(group.project) }" aria-hidden="true">{{ group.project.charAt(0).toUpperCase() }}</span></span>
              <span class="clip">{{ group.project }}</span>
              <span class="meta waiting">{{ group.waiting || '' }}</span>
            </div>
            <MockRow
              v-for="id in group.rows" :key="id" :row="view(id, false)"
              @select="open(id)" @talk="open(id)" @action="(a) => onAction(id, a)"
              @dragstart="dragging = { id, from: 'list' }" @dragend="endDrag"
            />
          </template>
        </div>
      </nav>

      <MockPane :world="world" :id="world.mic" :name="name" @bring="bring(world.mic)" @leave="leave(world.mic)" />
    </div>

    <div class="demo">
      <span class="demo-label">Demo</span>
      <button type="button" @click="world = nextClip(world)">Next clip</button>
      <button type="button" @click="newMessageSomewhere">New message</button>
      <button type="button" @click="reset">Reset</button>
      <p class="playing">{{ playingLine }}</p>
    </div>
  </div>
</template>

<style scoped>
.dwin { display:flex; flex-direction:column; gap:10px; box-sizing:border-box; font-family:var(--sans); color:var(--ink); }
.dtop { display:flex; padding-bottom:10px; border-bottom:1px solid var(--line); }
.dbody { display:grid; grid-template-columns:var(--railw) minmax(0,1fr); gap:12px; align-items:stretch; }

/* The list: AgentTabs' grid. */
.dlist { display:flex; flex-direction:column; gap:6px; min-width:0; padding:2px; }
.projects { display:flex; flex-direction:column; gap:2px; min-height:60px; border-radius:8px; }
.projects.drop { background:color-mix(in srgb, var(--cyan) 6%, transparent); outline:1px dashed color-mix(in srgb, var(--cyan) 45%, transparent); }
.head { display:grid; grid-template-columns:var(--lead) minmax(0,1fr) var(--meta); column-gap:var(--gap); padding:0 var(--padX); box-sizing:border-box; width:100%; height:var(--head); align-items:center; margin-top:var(--groupGap); font:600 11px/1 var(--sans); letter-spacing:.02em; color:var(--muted); }
.projects > .head:first-child { margin-top:2px; }
.lead { display:flex; align-items:center; justify-content:center; width:var(--lead); }
.meta { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.clip { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
.badge { width:14px; height:14px; border-radius:4px; font:700 9px/14px var(--sans); letter-spacing:0; text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.waiting { font-weight:600; color:var(--waiting); }

/* The stage: A's lit band above the projects. */
.stage { display:flex; flex-direction:column; gap:2px; padding:0 0 4px; border:1px solid color-mix(in srgb, var(--cyan) 45%, transparent); border-radius:8px; background:color-mix(in srgb, var(--cyan) 6%, transparent); }
.stage .head { margin-top:2px; color:var(--cyan); }
.stage .spk { width:13px; height:13px; }
.stage.drop { border-color:var(--cyan); background:color-mix(in srgb, var(--cyan) 14%, transparent); }
.stage-empty { margin:0; padding:10px var(--padX) 8px calc(var(--padX) + var(--lead) + var(--gap)); font:11px/16px var(--sans); color:var(--muted); }

/* Story chrome: not part of the proposal. */
.demo { display:flex; flex-wrap:wrap; align-items:center; gap:6px; padding-top:8px; border-top:1px solid var(--line); }
.demo-label { font:700 9px var(--mono, monospace); letter-spacing:.14em; text-transform:uppercase; color:var(--faint); }
.demo button { height:24px; padding:0 8px; font:11px var(--sans); color:var(--ink); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:6px; cursor:pointer; }
.demo button:hover { border-color:var(--cyan); }
.playing { flex-basis:100%; margin:2px 0 0; font:11px/15px var(--mono, monospace); color:var(--muted); }
</style>
