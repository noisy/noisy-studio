<script setup lang="ts">
// Lab/WhoYouHear, variant D: the AGENTS · OUTPUT group with three modes
// (Focus | Stage | ADHD) and the stage strip - one badge per conversation on
// stage, "+" to bring one on, and the mic's conversation after a divider
// when it is heard only because the mic is there.
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { projectHue } from "../../components/tabDetails";
import { CONVERSATIONS } from "./fixtures";
import { heardBecause, offStage, stageBadges, type Mode, type World } from "./model";

const props = withDefaults(defineProps<{ world: World; badges?: number }>(), { badges: 5 });
const emit = defineEmits<{ mode: [mode: Mode]; add: [id: string]; remove: [id: string] }>();

// Geometry: the strip keeps its width in every mode (fixed-slot rule).
const BADGE_PX = 22;
const GAP_PX = 4;
const DIVIDER_PX = 9;
const PICKER_PX = 232;
const stripPx = computed(() => (props.badges + 1) * (BADGE_PX + GAP_PX) + DIVIDER_PX + BADGE_PX);
const vars = computed(() => ({ "--badge": `${BADGE_PX}px`, "--bgap": `${GAP_PX}px`, "--divider": `${DIVIDER_PX}px`, "--strip": `${stripPx.value}px`, "--picker": `${PICKER_PX}px` }));

const MODES: { id: Mode; label: string; title: string }[] = [
  { id: "focus", label: "Focus", title: "Hear only the conversation the mic is on" },
  { id: "stage", label: "Stage", title: "Hear the conversations on stage, and the mic's" },
  { id: "adhd", label: "ADHD", title: "Hear every conversation but the muted ones" },
];

const conv = (id: string) => CONVERSATIONS.find((c) => c.id === id)!;
const initials = (id: string) => conv(id).label.split(/\s+/).slice(0, 2).map((word) => word.charAt(0).toUpperCase()).join("");
const live = computed(() => props.world.mode === "stage");
const strip = computed(() => stageBadges(props.world, props.badges));
const guest = computed(() => (live.value && heardBecause(props.world, props.world.mic) === "mic" ? props.world.mic : null));
const isMuted = (id: string) => props.world.muted.includes(id);
function memberTitle(id: string) {
  if (!live.value) return `${conv(id).label} - on stage, kept while ${props.world.mode === "focus" ? "Focus" : "ADHD"} is on`;
  return id === props.world.mic ? `${conv(id).label} - on stage, the mic is here` : `${conv(id).label} - on stage`;
}

// The "+" picker: an overlay under the strip, closed by a pick, Escape or a
// click anywhere else.
const open = ref(false);
const root = ref<HTMLElement | null>(null);
const candidates = computed(() => offStage(props.world, CONVERSATIONS.map((c) => c.id)));
function onOutside(event: PointerEvent) {
  if (root.value && !root.value.contains(event.target as Node)) close();
}
function close() {
  open.value = false;
  document.removeEventListener("pointerdown", onOutside);
}
async function toggle() {
  if (open.value) return close();
  open.value = true;
  document.addEventListener("pointerdown", onOutside);
  await nextTick();
  root.value?.querySelector<HTMLButtonElement>(".pickrow:not(:disabled)")?.focus();
}
function choose(id: string) {
  emit("add", id);
  close();
}
watch(live, (on) => { if (!on) close(); });
onBeforeUnmount(close);
</script>

<template>
  <fieldset ref="root" class="group" :style="vars" @keydown.esc="close">
    <legend>Agents · output</legend>
    <span class="modes" role="group" aria-label="Who you hear">
      <button
        v-for="option in MODES" :key="option.id" type="button" class="mode" :class="{ on: world.mode === option.id }"
        :aria-pressed="world.mode === option.id" :title="option.title" @click="emit('mode', option.id)"
      >{{ option.label }}</button>
    </span>
    <span class="strip" :class="{ off: !live }" role="group" aria-label="On stage">
      <span
        v-for="id in strip.shown" :key="id" class="member" :class="{ mic: id === world.mic }"
        :style="{ '--hue': projectHue(conv(id).project) }" :title="memberTitle(id)"
      >
        {{ initials(id) }}
        <button v-if="live" type="button" class="unstage" :aria-label="`Take ${conv(id).label} off stage`" title="Leave stage" @click="emit('remove', id)">✕</button>
      </span>
      <span v-if="strip.more.length" class="member more" :title="strip.more.map((id) => conv(id).label).join(', ')">+{{ strip.more.length }}</span>
      <button
        type="button" class="addone" :disabled="!live" title="Bring a conversation on stage"
        aria-haspopup="menu" :aria-expanded="open" @click="toggle"
      >+</button>
      <span class="divider" :class="{ shown: !!guest }" aria-hidden="true" />
      <span
        v-if="guest" class="member guest mic" :style="{ '--hue': projectHue(conv(guest).project) }"
        :title="`${conv(guest).label} - heard because the mic is here, not on stage`"
      >{{ initials(guest) }}</span>
      <div v-if="open" class="picker" role="menu" aria-label="Bring on stage">
        <p class="pickhead">Bring on stage</p>
        <button
          v-for="id in candidates" :key="id" type="button" class="pickrow" role="menuitem" :disabled="isMuted(id)"
          :title="isMuted(id) ? `${conv(id).label} - muted by hand, silent in every mode` : `Hear ${conv(id).label} on stage`"
          @click="choose(id)"
        >
          <span class="minibadge" :style="{ '--hue': projectHue(conv(id).project) }" aria-hidden="true">{{ conv(id).project.charAt(0).toUpperCase() }}</span>
          <span class="clip">{{ conv(id).label }}</span>
          <svg v-if="isMuted(id)" class="pickmute" viewBox="0 0 14 14" aria-label="muted">
            <path d="M2 5.2 L5 5.2 L8.2 2.6 L8.2 11.4 L5 8.8 L2 8.8 Z" fill="currentColor" />
            <line x1="10" y1="5" x2="13" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            <line x1="13" y1="5" x2="10" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          </svg>
          <span v-else class="pickcount">{{ world.waiting[id] || '' }}</span>
        </button>
        <p v-if="!candidates.length" class="pickempty">Everyone is on stage</p>
      </div>
    </span>
  </fieldset>
</template>

<style scoped>
/* The header group, scaled down from HeaderVoiceControls. */
.group { position:relative; z-index:5; display:flex; align-items:center; gap:8px; margin:0; padding:2px 8px 6px; border:1px solid var(--line); border-radius:10px; height:46px; box-sizing:border-box; }
legend { padding:0 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.modes { display:flex; flex:none; }
.mode { width:52px; height:30px; padding:0; margin-left:-1px; font:600 12px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:0; cursor:pointer; }
.mode:first-child { margin-left:0; border-radius:7px 0 0 7px; }
.mode:last-child { border-radius:0 7px 7px 0; }
/* The picked mode is cyan, not red: choosing a mode is not a mute. */
.mode.on { position:relative; color:var(--ink); background:var(--surface-hover); border-color:var(--cyan); }
.mode:hover:not(.on) { color:var(--ink); }

/* The stage strip: same width in every mode; dim and inert when Stage is off. */
.strip { position:relative; flex:none; display:flex; align-items:center; gap:var(--bgap); width:var(--strip); }
.strip.off > :not(.picker) { opacity:.35; }
.member { position:relative; flex:none; width:var(--badge); height:var(--badge); box-sizing:border-box; border-radius:5px; font:700 9px/var(--badge) var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); cursor:default; }
/* The mic: the same green bar as its row. */
.member.mic::after { content:""; position:absolute; left:5px; right:5px; bottom:-5px; height:3px; border-radius:2px; background:var(--green); }
/* Heard because of the mic, not on stage: an outline, not a filled badge. */
.member.guest { line-height:calc(var(--badge) - 2px); color:var(--ink); background:transparent; border:1px dashed hsl(var(--hue, 0) 45% 50%); }
.member.more { color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); line-height:calc(var(--badge) - 2px); font-weight:600; }
.unstage { position:absolute; top:-6px; right:-6px; display:none; width:14px; height:14px; padding:0; box-sizing:border-box; font:9px/12px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:50%; cursor:pointer; }
.member:hover .unstage, .member:focus-within .unstage { display:block; }
.unstage:hover, .unstage:focus-visible { color:var(--cyan); border-color:var(--cyan); }
.addone { flex:none; width:var(--badge); height:var(--badge); padding:0; box-sizing:border-box; font:600 14px/18px var(--sans); color:var(--muted); background:none; border:1px dashed var(--line-strong); border-radius:5px; cursor:pointer; }
.addone:hover:not(:disabled), .addone[aria-expanded="true"] { color:var(--cyan); border-color:var(--cyan); }
.addone:disabled { cursor:default; }
/* Divides the stage from the conversation heard only because of the mic. */
.divider { flex:none; width:1px; height:18px; margin:0 calc((var(--divider) - 1px) / 2 - var(--bgap)); background:var(--line); visibility:hidden; }
.divider.shown { visibility:visible; }

/* The picker: an overlay (overlay, don't push), solid and shadowed. */
.picker { position:absolute; top:calc(100% + 10px); left:0; z-index:30; width:var(--picker); padding:6px; box-sizing:border-box; display:flex; flex-direction:column; gap:2px; background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:8px; box-shadow:0 8px 24px rgba(0,0,0,.35); }
.pickhead { margin:0; padding:2px 6px 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.pickrow { display:grid; grid-template-columns:12px minmax(0,1fr) 22px; align-items:center; gap:8px; height:28px; padding:0 6px; font:13px var(--sans); text-align:left; color:var(--ink); background:none; border:0; border-radius:5px; cursor:pointer; }
.pickrow:hover:not(:disabled), .pickrow:focus-visible { background:var(--surface-hover); outline:none; }
.pickrow:disabled { color:var(--faint); cursor:default; }
.minibadge { width:12px; height:12px; border-radius:3px; font:700 8px/12px var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.clip { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
.pickcount { justify-self:end; font:600 11px var(--sans); font-variant-numeric:tabular-nums; color:var(--waiting); }
.pickmute { justify-self:end; width:13px; height:13px; color:var(--red); }
.pickempty { margin:0; padding:6px; font-size:11px; color:var(--muted); }
</style>
