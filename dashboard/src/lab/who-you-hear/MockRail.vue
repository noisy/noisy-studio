<script setup lang="ts">
// Lab/WhoYouHear: the AGENTS · OUTPUT switch and the conversation list,
// mocked with local state, in five treatments (rowView.ts) of one rule
// (model.ts).
import { computed, onBeforeUnmount, ref } from "vue";
import { projectHue } from "../../components/tabDetails";
import MockRow from "./MockRow.vue";
import type { RowView, Variant } from "./rowView";
import { CONVERSATIONS, PROJECTS, initialWorld } from "./fixtures";
import { clearPicks, extraPicks, hears, inLine, moveMic, newMessage, nextClip, pick, seatOn, setMode, unpick, type Mode } from "./model";

const props = withDefaults(
  defineProps<{ variant: Variant; width?: number; picked?: string[]; folded?: string[]; mode?: Mode; idle?: boolean; demo?: boolean }>(),
  { width: 268, picked: () => [], folded: () => [], mode: "focus", idle: false, demo: true },
);

// Geometry: the AgentTabs GRID, so rows line up with the real list.
const GRID = { padX: 8, lead: 16, gap: 8, meta: 32, row: 48, head: 24, groupGap: 16 };
const SEATS = 3;
const NOTICE_MS = 3200;
const gridVars = Object.fromEntries(Object.entries(GRID).map(([key, px]) => [`--${key}`, `${px}px`]));

// `idle`: nothing plays at the start, so the heard row shows its mark.
const start = () => (props.idle ? { ...initialWorld(props.picked, props.mode), playing: null } : initialWorld(props.picked, props.mode));
const world = ref(start());
const viewed = ref("release");
const folded = ref(new Set(props.folded));
const dragging = ref<string | null>(null);
const dropOn = ref<string | null>(null); // "stage" | "rail" | "seat-N"
const notice = ref("");
let noticeTimer: ReturnType<typeof setTimeout> | undefined;
onBeforeUnmount(() => clearTimeout(noticeTimer));
let messages = 0;

const conv = (id: string) => CONVERSATIONS.find((c) => c.id === id)!;
const focus = computed(() => world.value.mode === "focus");
const picks = computed(() => extraPicks(world.value));
const isMuted = (id: string) => world.value.muted.includes(id);
const heard = (id: string) => hears(world.value, id);
const canPick = computed(() => props.variant === "stage" || props.variant === "lit" || props.variant === "seats");
const pickable = (id: string) => canPick.value && focus.value && id !== world.value.mic && !isMuted(id);

function say(text: string) {
  notice.value = text;
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.value = ""; }, NOTICE_MS);
}
function doPick(id: string) {
  const result = pick(world.value, id, props.variant === "seats" ? SEATS : undefined);
  world.value = result.world;
  if (result.steppedDown) say(`${conv(result.steppedDown).label} left its seat`);
}
const doUnpick = (id: string) => { world.value = unpick(world.value, id); };
const togglePick = (id: string) => (world.value.picked.includes(id) ? doUnpick(id) : doPick(id));
const talk = (id: string) => { world.value = moveMic(world.value, id); viewed.value = id; };
const pickMode = (mode: Mode) => { world.value = setMode(world.value, mode); };

// The one status glyph: hand-mute > (today: outside the focus) > speaking >
// up next > parked count > heard. Red only for a mute somebody chose.
function glyph(id: string): RowView["glyph"] {
  const w = world.value;
  const parked = w.waiting[id] ?? 0;
  if (isMuted(id)) return parked ? { kind: "mutecount", n: parked, title: `Muted · ${parked} held back` } : { kind: "mutespk", title: "Muted" };
  if (props.variant === "today" && !heard(id)) return parked ? { kind: "mutecount", n: parked, title: `Focus on another conversation · ${parked} waiting` } : { kind: "mutespk", title: "Focus on another conversation" };
  if (w.playing?.from === id) return { kind: "eq", title: "Speaking" };
  if (inLine(w, id)) return { kind: "next", title: `Up next · ${inLine(w, id)} in line` };
  if (parked) return { kind: "count", n: parked, title: `${parked} waiting for you` };
  if (props.variant !== "today" && focus.value && heard(id)) return { kind: "heard", title: id === w.mic ? "You hear it: you talk here" : "You hear it" };
  return { kind: "none", title: "Ready" };
}

function view(id: string, inStage = false): RowView {
  const w = world.value;
  const c = conv(id);
  const picked = w.picked.includes(id);
  const actions: RowView["actions"] = [];
  if (pickable(id) && props.variant === "stage") actions.push(picked ? { id: "unpick", label: "Leave stage", title: "Back to its project - it waits again" } : { id: "pick", label: "Bring on stage", title: "Hear it too" });
  if (pickable(id) && props.variant === "seats") actions.push(picked ? { id: "unpick", label: "Leave seat", title: "Free its seat - it waits again" } : { id: "pick", label: "Take a seat", title: "Hear it too" });
  return {
    conv: c,
    glyph: glyph(id),
    mic: id === w.mic,
    viewing: id === viewed.value,
    quiet: props.variant !== "today" && !heard(id), // a hand-muted row is not heard either; its red glyph says why
    waited: (w.waiting[id] ?? 0) && !isMuted(id) && !heard(id) ? c.waited : "",
    leadToggle: props.variant === "lit" && pickable(id) ? { on: picked, title: picked ? "Stop hearing it" : "Hear this too" } : null,
    actions,
    badge: inStage,
    draggable: (props.variant === "stage" || props.variant === "seats") && (pickable(id) || (inStage && picked)),
  };
}

// A: the stage - the mic's row and the picks, on top, once anything is picked.
const stageRows = computed(() => (props.variant === "stage" && focus.value && picks.value.length ? [world.value.mic, ...picks.value] : []));
const showStage = computed(() => props.variant === "stage" && focus.value && (stageRows.value.length > 0 || dragging.value !== null));

// A folded project still shows every row you hear (in Focus), the speaking
// one and the one you look at.
const keptFolded = (id: string) => (focus.value && heard(id)) || world.value.playing?.from === id || id === viewed.value || id === world.value.mic;
const groups = computed(() => PROJECTS.map((project) => {
  const all = CONVERSATIONS.filter((c) => c.project === project && !stageRows.value.includes(c.id));
  const isFolded = folded.value.has(project);
  const waiting = CONVERSATIONS.filter((c) => c.project === project && !isMuted(c.id)).reduce((sum, c) => sum + (world.value.waiting[c.id] ?? 0), 0);
  const longest = CONVERSATIONS.find((c) => c.project === project && !isMuted(c.id) && (world.value.waiting[c.id] ?? 0) > 0)?.waited ?? "";
  return { project, folded: isFolded, waiting, longest, rows: all.filter((c) => !isFolded || keptFolded(c.id)).map((c) => c.id) };
}));
function toggleFold(project: string) {
  const next = new Set(folded.value);
  if (!next.delete(project)) next.add(project);
  folded.value = next;
}

// C: the seats - the mic always sits on the first one.
const seats = computed(() => {
  const taken = [world.value.mic, ...picks.value];
  return Array.from({ length: SEATS }, (_, index) => taken[index] ?? null);
});
const initials = (id: string) => conv(id).label.split(/\s+/).slice(0, 2).map((word) => word.charAt(0).toUpperCase()).join("");
function seatTitle(id: string | null, index: number) {
  if (!focus.value) return "ADHD: you hear everyone";
  if (!id) return "Free seat - drag a conversation here";
  return index === 0 ? `${conv(id).label} - the mic's seat` : `${conv(id).label} - click to free the seat`;
}
function onSeatClick(id: string | null, index: number) {
  if (focus.value && id && index > 0) doUnpick(id);
}

// Drag: A drops onto the stage (or back onto the list), C onto a seat.
function onDrop(target: string) {
  const id = dragging.value;
  dragging.value = null;
  dropOn.value = null;
  if (!id) return;
  if (target === "stage") doPick(id);
  else if (target === "rail" && props.variant === "stage" && world.value.picked.includes(id)) doUnpick(id);
  else if (target.startsWith("seat-")) {
    const index = Number(target.slice(5));
    if (index === 0) return;
    const result = seatOn(world.value, id, seats.value[index], SEATS);
    world.value = result.world;
    if (result.steppedDown) say(`${conv(result.steppedDown).label} left its seat`);
  }
}

// Demo controls (story chrome, not UI).
function newMessageSomewhere() {
  const ids = CONVERSATIONS.map((c) => c.id);
  messages += 1;
  world.value = newMessage(world.value, ids[(messages * 3) % ids.length]);
}
const reset = () => { world.value = start(); viewed.value = "release"; folded.value = new Set(props.folded); notice.value = ""; };
const playingLine = computed(() => {
  const w = world.value;
  const now = w.playing ? conv(w.playing.from).label : "nothing";
  const then = w.queue.map((clip) => conv(clip.from).label);
  return `Playing: ${now}${then.length ? ` · then ${then.join(", ")}` : ""}`;
});
</script>

<template>
  <div class="mock" :style="{ ...gridVars, width: `${width}px` }">
    <fieldset class="group">
      <legend>Agents · output</legend>
      <span class="modes" role="group" aria-label="Who you hear">
        <button
          v-for="option in (['focus', 'adhd'] as const)" :key="option" type="button" class="mode" :class="{ on: world.mode === option }"
          :aria-pressed="world.mode === option" :title="option === 'focus' ? 'Hear the conversation you talk to' : 'Hear every conversation'"
          @click="pickMode(option)"
        >{{ option === 'focus' ? 'Focus' : 'ADHD' }}</button>
      </span>
      <span v-if="variant === 'lit' && focus && picks.length" class="readout" :title="`You hear ${picks.length + 1} conversations`">
        Hearing {{ picks.length + 1 }}
        <button type="button" class="clear" title="Back to the one you talk to" @click="world = clearPicks(world)">×</button>
      </span>
      <span v-if="variant === 'seats'" class="seats" :class="{ all: !focus }">
        <button
          v-for="(id, index) in seats" :key="index" type="button" class="seat"
          :class="{ taken: !!id, mic: index === 0 && !!id, drop: dropOn === `seat-${index}` }"
          :style="id ? { '--hue': projectHue(conv(id).project) } : undefined"
          :title="seatTitle(id, index)" :disabled="!focus"
          @click="onSeatClick(id, index)"
          @dragover.prevent="dropOn = `seat-${index}`" @dragleave="dropOn = null" @drop.prevent="onDrop(`seat-${index}`)"
        >{{ id ? initials(id) : '+' }}</button>
      </span>
    </fieldset>
    <p v-if="variant === 'seats'" class="notice" aria-live="polite">{{ notice }}</p>

    <nav class="rail" aria-label="Conversations">
      <section
        v-if="showStage" class="stage" :class="{ drop: dropOn === 'stage' }"
        @dragover.prevent="dropOn = 'stage'" @dragleave="dropOn = null" @drop.prevent="onDrop('stage')"
      >
        <div class="head">
          <span class="lead">
            <svg class="spk" viewBox="0 0 14 14" aria-hidden="true">
              <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" fill="currentColor" />
              <path d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            </svg>
          </span>
          <span>On stage</span>
          <span class="meta">{{ stageRows.length || '' }}</span>
        </div>
        <MockRow
          v-for="id in stageRows" :key="id" :row="view(id, true)"
          @select="viewed = id" @talk="talk(id)" @action="(a) => (a === 'pick' ? doPick(id) : doUnpick(id))"
          @dragstart="dragging = id" @dragend="dragging = null; dropOn = null"
        />
        <p v-if="!stageRows.length" class="stage-empty">Drop here to hear it too</p>
      </section>

      <div class="projects" @dragover.prevent @drop.prevent="onDrop('rail')">
        <template v-for="group in groups" :key="group.project">
          <div
            class="head project-head" :class="{ folded: group.folded }" role="button" tabindex="0" :aria-expanded="!group.folded"
            :title="`Click to ${group.folded ? 'unfold' : 'fold'}`"
            @click="toggleFold(group.project)" @keydown.enter.prevent="toggleFold(group.project)"
          >
            <span class="lead"><span class="badge" :style="{ '--hue': projectHue(group.project) }" aria-hidden="true">{{ group.project.charAt(0).toUpperCase() }}</span></span>
            <span class="project-title">
              <span class="clip">{{ group.project }}</span>
              <span class="chev" :class="{ open: !group.folded }" aria-hidden="true">▸</span>
              <span v-if="group.folded && group.waiting" class="waiting">{{ group.waiting }}</span>
            </span>
            <span class="meta" :class="group.folded ? 'longest' : 'waiting'">{{ group.folded ? (group.waiting ? group.longest : '') : (group.waiting || '') }}</span>
          </div>
          <MockRow
            v-for="id in group.rows" :key="id" :row="view(id)"
            @select="viewed = id" @talk="talk(id)" @toggle="togglePick(id)" @action="(a) => (a === 'pick' ? doPick(id) : doUnpick(id))"
            @dragstart="dragging = id" @dragend="dragging = null; dropOn = null"
          />
        </template>
      </div>
    </nav>

    <div v-if="demo" class="demo">
      <span class="demo-label">Demo</span>
      <button type="button" @click="world = nextClip(world)">Next clip</button>
      <button type="button" @click="newMessageSomewhere">New message</button>
      <button type="button" @click="reset">Reset</button>
      <p class="playing">{{ playingLine }}</p>
    </div>
  </div>
</template>

<style scoped>
.mock { display:flex; flex-direction:column; gap:8px; box-sizing:border-box; font-family:var(--sans); color:var(--ink); }

/* The header switch, scaled down from HeaderVoiceControls. */
.group { display:flex; align-items:center; gap:6px; margin:0; padding:2px 6px 6px; border:1px solid var(--line); border-radius:10px; min-width:0; height:46px; box-sizing:border-box; }
legend { padding:0 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.modes { display:flex; flex:none; }
.mode { width:56px; height:30px; padding:0; font:600 12px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:0; cursor:pointer; }
.mode:first-child { border-radius:7px 0 0 7px; }
.mode:last-child { border-radius:0 7px 7px 0; margin-left:-1px; }
.mode.on { position:relative; color:var(--ink); background:var(--surface-hover); border-color:var(--cyan); }
.mode:hover:not(.on) { color:var(--ink); }
.readout { display:inline-flex; align-items:center; gap:4px; margin-left:2px; font:600 11px var(--sans); color:var(--cyan); white-space:nowrap; }
.clear { width:18px; height:18px; padding:0; font:13px/16px var(--sans); color:var(--muted); background:none; border:1px solid var(--line-strong); border-radius:4px; cursor:pointer; }
.clear:hover { color:var(--ink); border-color:var(--cyan); }
.seats { display:flex; gap:4px; margin-left:2px; }
.seats.all { opacity:.35; }
.seat { position:relative; width:28px; height:28px; padding:0; box-sizing:border-box; font:700 10px/26px var(--sans); color:var(--faint); background:var(--panel-solid); border:1px solid var(--line); border-radius:6px; cursor:default; }
.seat.taken { color:#fff; background:hsl(var(--hue, 0) 45% 42%); border-color:var(--cyan); cursor:pointer; }
.seat.mic { cursor:default; }
.seat.mic::after { content:""; position:absolute; left:6px; right:6px; bottom:-5px; height:3px; border-radius:2px; background:var(--green); }
.seat.drop { outline:2px solid var(--cyan); outline-offset:1px; }
.notice { margin:-4px 0 0; height:14px; font:11px/14px var(--sans); color:var(--muted); }

/* The list: AgentTabs' grid. */
.rail { display:flex; flex-direction:column; gap:2px; padding:2px; }
.projects { display:flex; flex-direction:column; gap:2px; }
.head { display:grid; grid-template-columns:var(--lead) minmax(0,1fr) var(--meta); column-gap:var(--gap); padding:0 var(--padX); box-sizing:border-box; width:100%; height:var(--head); align-items:center; margin-top:var(--groupGap); font:600 11px/1 var(--sans); letter-spacing:.02em; color:var(--muted); }
.projects > .head:first-child { margin-top:2px; }
.lead { display:flex; align-items:center; justify-content:center; width:var(--lead); }
.meta { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.clip { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
.badge { width:14px; height:14px; border-radius:4px; font:700 9px/14px var(--sans); letter-spacing:0; text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.project-head { cursor:pointer; }
.project-head:hover { color:var(--ink); }
.project-title { display:flex; align-items:center; gap:6px; min-width:0; }
.chev { flex:none; font-size:10px; color:var(--faint); opacity:0; transition:transform .12s; }
.chev.open { transform:rotate(90deg); }
.project-head:hover .chev, .project-head.folded .chev { opacity:1; }
.waiting { font-weight:600; color:var(--waiting); }
.longest { font-weight:400; color:var(--waiting); }

/* A: the stage, a lit band above the projects. */
.stage { display:flex; flex-direction:column; gap:2px; padding:0 0 4px; border:1px solid color-mix(in srgb, var(--cyan) 45%, transparent); border-radius:8px; background:color-mix(in srgb, var(--cyan) 6%, transparent); }
.stage .head { margin-top:2px; color:var(--cyan); }
.stage .spk { width:13px; height:13px; }
.stage.drop { border-color:var(--cyan); background:color-mix(in srgb, var(--cyan) 14%, transparent); }
.stage-empty { margin:0; padding:10px var(--padX) 8px calc(var(--padX) + var(--lead) + var(--gap)); font:11px/16px var(--sans); color:var(--muted); }

/* Story chrome: not part of the proposal. */
.demo { display:flex; flex-wrap:wrap; align-items:center; gap:6px; margin-top:8px; padding-top:8px; border-top:1px solid var(--line); }
.demo-label { font:700 9px var(--mono, monospace); letter-spacing:.14em; text-transform:uppercase; color:var(--faint); }
.demo button { height:24px; padding:0 8px; font:11px var(--sans); color:var(--ink); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:6px; cursor:pointer; }
.demo button:hover { border-color:var(--cyan); }
.playing { flex-basis:100%; margin:2px 0 0; font:11px/15px var(--mono, monospace); color:var(--muted); }
</style>
