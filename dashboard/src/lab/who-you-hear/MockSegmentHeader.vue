<script setup lang="ts">
// Lab/WhoYouHear, variants E1-E4: D's header with the members moved onto
// the middle segment, so nothing sits right of ADHD. One model (model.ts),
// four placements:
//   in-segment - the segment holds its name, the badges and "+";
//   stack      - an avatar stack and a count; a click opens the members;
//   under      - a tray hangs from the segment, one line below the switch;
//   two-line   - the name over a row of small badges, inside the segment.
// The middle mode's words come from names.ts. Local state only.
import { computed, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { projectHue } from "../../components/tabDetails";
import { CONVERSATIONS } from "./fixtures";
import { heardViaMicOnly, offStage, stageBadges, type Mode, type World } from "./model";
import { viaMicLine, type ModeName } from "./names";

export type Placement = "in-segment" | "stack" | "under" | "two-line";

const props = withDefaults(defineProps<{ world: World; placement: Placement; name: ModeName; slots?: number }>(), { slots: 4 });
const emit = defineEmits<{ mode: [mode: Mode]; add: [id: string]; remove: [id: string] }>();

// Geometry: the shipped switch (HeaderVoiceControls), then each placement's
// badge size. Every slot is reserved, so the header keeps one width whoever
// is in the set and whichever mode is on (fixed-slot rule).
const SEGMENT_PX = 62;
const SEGMENT_H_PX = 40;
const BADGE_PX: Record<Placement, number> = { "in-segment": 22, stack: 22, under: 18, "two-line": 16 };
const GAP_PX: Record<Placement, number> = { "in-segment": 4, stack: 4, under: 4, "two-line": 3 };
const STACK_SLOTS = 3; // stack: two faces and a count, or three faces
const STACK_OVERLAP_PX = 7;
const STACK_COUNT_PX = 22; // "+N" beside the faces, not under them
const DIVIDER_PX = 9;
const PICKER_PX = 252;
const badgePx = computed(() => BADGE_PX[props.placement]);
const gapPx = computed(() => GAP_PX[props.placement]);
const slotCount = computed(() => (props.placement === "stack" ? STACK_SLOTS : props.slots));
// The badges, "+" and the dashed badge's slot, side by side.
const trackPx = computed(() => slotCount.value * (badgePx.value + gapPx.value) + badgePx.value + DIVIDER_PX + badgePx.value);
const facePx = (faces: number) => BADGE_PX.stack + (faces - 1) * (BADGE_PX.stack - STACK_OVERLAP_PX);
const stackPx = Math.max(facePx(STACK_SLOTS), facePx(STACK_SLOTS - 1) + STACK_COUNT_PX);
const vars = computed(() => ({
  "--segment": `${SEGMENT_PX}px`, "--segment-h": `${SEGMENT_H_PX}px`, "--badge": `${badgePx.value}px`, "--bgap": `${gapPx.value}px`,
  "--divider": `${DIVIDER_PX}px`, "--track": `${trackPx.value}px`, "--stack": `${stackPx}px`, "--overlap": `${STACK_OVERLAP_PX}px`, "--picker": `${PICKER_PX}px`,
}));

const conv = (id: string) => CONVERSATIONS.find((c) => c.id === id)!;
const initials = (id: string) => conv(id).label.split(/\s+/).slice(0, 2).map((word) => word.charAt(0).toUpperCase()).join("");
const hue = (id: string) => ({ "--hue": projectHue(conv(id).project) });
const live = computed(() => props.world.mode === "stage");
const strip = computed(() => stageBadges(props.world, slotCount.value));
const guest = computed(() => heardViaMicOnly(props.world));
const isMuted = (id: string) => props.world.muted.includes(id);
const modeTitle: Record<Mode, string> = {
  focus: "Hear only the conversation the mic is on",
  stage: "Hear the conversations you chose, and the mic's",
  adhd: "Hear every conversation but the muted ones",
};
function memberTitle(id: string) {
  if (!live.value) return `${conv(id).label} - ${props.name.on}, kept while ${props.world.mode === "focus" ? "Focus" : "ADHD"} is on`;
  return id === props.world.mic ? `${conv(id).label} - ${props.name.on}, the mic is here` : `${conv(id).label} - ${props.name.on}`;
}
const guestTitle = (id: string) => `${conv(id).label} - ${viaMicLine(props.name)}`;

// The middle segment: off, a click anywhere on it picks the mode (its
// badges are inert); on, the stack opens its members.
function onSegment() {
  if (!live.value) emit("mode", "stage");
  else if (props.placement === "stack") toggle();
}

// The popover: "+" opens the add list; the stack opens members, the dashed
// one and the add list. An overlay, closed by a pick, Escape or a click
// anywhere else.
const open = ref(false);
const root = ref<HTMLElement | null>(null);
// The stack gives the dashed one a row of its own, so its add list skips it.
const candidates = computed(() => offStage(props.world, CONVERSATIONS.map((c) => c.id)).filter((id) => id !== guest.value || props.placement !== "stack"));
function onOutside(event: PointerEvent) {
  if (root.value && !root.value.contains(event.target as Node)) close();
}
function close() {
  open.value = false;
  document.removeEventListener("pointerdown", onOutside);
}
async function toggle() {
  if (open.value) return close();
  if (!live.value) return;
  open.value = true;
  document.addEventListener("pointerdown", onOutside);
  await nextTick();
  root.value?.querySelector<HTMLButtonElement>(".pop button:not(:disabled)")?.focus();
}
function choose(id: string) {
  emit("add", id);
  if (props.placement !== "stack") close();
}
watch(live, (on) => { if (!on) close(); });
onBeforeUnmount(close);
</script>

<template>
  <fieldset ref="root" class="egroup" :class="`p-${placement}`" :style="vars" @keydown.esc="close">
    <legend>Agents · output</legend>
    <span class="switch" role="group" aria-label="Who you hear">
      <button type="button" class="mode" data-mode="focus" :class="{ on: world.mode === 'focus' }" :aria-pressed="world.mode === 'focus'" :title="modeTitle.focus" @click="emit('mode', 'focus')">Focus</button>

      <!-- E2: one button - the name, the faces, the count. -->
      <button
        v-if="placement === 'stack'" type="button" class="seg" data-mode="stage" :class="{ on: live }"
        :aria-pressed="live" :aria-haspopup="live ? 'dialog' : undefined" :aria-expanded="live ? open : undefined"
        :title="live ? `${name.heading}: who you hear` : modeTitle.stage" @click="onSegment"
      >
        <span class="segname">{{ name.label }}</span>
        <span class="faces" :class="{ off: !live }" aria-hidden="true">
          <span v-if="!strip.shown.length" class="member empty" />
          <span v-for="(id, index) in strip.shown" :key="id" class="member" :class="{ mic: id === world.mic }" :style="{ ...hue(id), zIndex: STACK_SLOTS - index }">{{ initials(id) }}</span>
          <span v-if="strip.more.length" class="count">+{{ strip.more.length }}</span>
        </span>
        <span class="guestslot" aria-hidden="true">
          <span v-if="guest" class="member guest mic" :style="hue(guest)" :title="guestTitle(guest)">{{ initials(guest) }}</span>
        </span>
        <span class="caret" :class="{ shown: live }" aria-hidden="true">▾</span>
      </button>

      <!-- E1, E3, E4: the name is the mode button; the members sit beside or under it. -->
      <span v-else class="seg" data-mode="stage" :class="{ on: live }" @click="onSegment">
        <button type="button" class="segname" :aria-pressed="live" :title="modeTitle.stage" @click.stop="emit('mode', 'stage')">{{ name.label }}</button>
        <span v-if="placement !== 'under'" class="track" :class="{ off: !live }" role="group" :aria-label="name.heading">
          <span v-for="id in strip.shown" :key="id" class="member" :class="{ mic: id === world.mic }" :style="hue(id)" :title="memberTitle(id)">
            {{ initials(id) }}
            <button v-if="live" type="button" class="unstage" :aria-label="`${name.remove}: ${conv(id).label}`" :title="name.remove" @click.stop="emit('remove', id)">✕</button>
          </span>
          <span v-if="strip.more.length" class="member more" :title="strip.more.map((id) => conv(id).label).join(', ')">+{{ strip.more.length }}</span>
          <button type="button" class="addone" :disabled="!live" :title="name.add" :aria-label="`${name.add}…`" aria-haspopup="menu" :aria-expanded="open" @click.stop="toggle">+</button>
          <span class="divider" :class="{ shown: !!guest }" aria-hidden="true" />
          <span class="guestslot">
            <span v-if="guest" class="member guest mic" :style="hue(guest)" :title="guestTitle(guest)">{{ initials(guest) }}</span>
          </span>
        </span>
        <!-- E3: the tray hangs from the segment, one line below the switch. -->
        <span v-else class="tray" :class="{ on: live }">
          <span class="track" :class="{ off: !live }" role="group" :aria-label="name.heading">
            <span v-for="id in strip.shown" :key="id" class="member" :class="{ mic: id === world.mic }" :style="hue(id)" :title="memberTitle(id)">
              {{ initials(id) }}
              <button v-if="live" type="button" class="unstage" :aria-label="`${name.remove}: ${conv(id).label}`" :title="name.remove" @click.stop="emit('remove', id)">✕</button>
            </span>
            <span v-if="strip.more.length" class="member more" :title="strip.more.map((id) => conv(id).label).join(', ')">+{{ strip.more.length }}</span>
              <button type="button" class="addone" :disabled="!live" :title="name.add" :aria-label="`${name.add}…`" aria-haspopup="menu" :aria-expanded="open" @click.stop="toggle">+</button>
            <span class="divider" :class="{ shown: !!guest }" aria-hidden="true" />
            <span class="guestslot">
              <span v-if="guest" class="member guest mic" :style="hue(guest)" :title="guestTitle(guest)">{{ initials(guest) }}</span>
            </span>
          </span>
        </span>
      </span>

      <button type="button" class="mode" data-mode="adhd" :class="{ on: world.mode === 'adhd' }" :aria-pressed="world.mode === 'adhd'" :title="modeTitle.adhd" @click="emit('mode', 'adhd')">ADHD</button>
    </span>

    <div v-if="open" class="pop" :role="placement === 'stack' ? 'dialog' : 'menu'" :aria-label="placement === 'stack' ? name.heading : name.add">
      <template v-if="placement === 'stack'">
        <p class="pophead">{{ name.heading }} · {{ world.stage.length }}</p>
        <div v-for="id in world.stage" :key="id" class="poprow">
          <span class="minibadge" :class="{ mic: id === world.mic }" :style="hue(id)" aria-hidden="true">{{ initials(id) }}</span>
          <span class="clip">{{ conv(id).label }}</span>
          <button type="button" class="popx" :aria-label="`${name.remove}: ${conv(id).label}`" :title="name.remove" @click="emit('remove', id)">✕</button>
        </div>
        <p v-if="!world.stage.length" class="popempty">Nobody yet</p>
        <div v-if="guest" class="poprow guestrow">
          <span class="minibadge guest mic" :style="hue(guest)" aria-hidden="true">{{ initials(guest) }}</span>
          <span class="clip">{{ conv(guest).label }} <span class="via">· via the mic</span></span>
          <button type="button" class="popadd" :title="`${name.add}: keep hearing it after the mic moves on`" @click="emit('add', guest)">{{ name.add }}</button>
        </div>
      </template>
      <p class="pophead" :class="{ split: placement === 'stack' }">{{ name.add }}</p>
      <button
        v-for="id in candidates" :key="id" type="button" class="pickrow" :role="placement === 'stack' ? undefined : 'menuitem'" :disabled="isMuted(id)"
        :title="isMuted(id) ? `${conv(id).label} - muted by hand, silent in every mode` : `${name.add}: ${conv(id).label}`"
        @click="choose(id)"
      >
        <span class="projbadge" :style="hue(id)" aria-hidden="true">{{ conv(id).project.charAt(0).toUpperCase() }}</span>
        <span class="clip">{{ conv(id).label }}</span>
        <svg v-if="isMuted(id)" class="pickmute" viewBox="0 0 14 14" aria-label="muted">
          <path d="M2 5.2 L5 5.2 L8.2 2.6 L8.2 11.4 L5 8.8 L2 8.8 Z" fill="currentColor" />
          <line x1="10" y1="5" x2="13" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          <line x1="13" y1="5" x2="10" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
        <span v-else class="pickcount">{{ world.waiting[id] || '' }}</span>
      </button>
      <p v-if="!candidates.length" class="popempty">Nobody left to add</p>
    </div>
  </fieldset>
</template>

<style scoped>
/* The header group at the shipped switch's size (HeaderVoiceControls). */
.egroup { position:relative; z-index:5; display:flex; align-items:flex-start; margin:0; padding:2px 8px 6px; border:1px solid var(--line); border-radius:10px; box-sizing:border-box; width:max-content; }
legend { padding:0 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.switch { display:flex; align-items:flex-start; flex:none; }
.mode, .seg { position:relative; flex:none; height:var(--segment-h); margin-left:-1px; box-sizing:border-box; font:600 13px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:0; }
.mode { width:var(--segment); padding:0; cursor:pointer; }
.mode:first-child { margin-left:0; border-radius:7px 0 0 7px; }
.mode:last-child { border-radius:0 7px 7px 0; }
/* The picked mode is cyan, not red: choosing a mode is not a mute. */
.mode.on, .seg.on { z-index:1; color:var(--ink); background:var(--surface-hover); border-color:var(--cyan); }
.mode:hover:not(.on), .seg:not(.on):hover { color:var(--ink); }
.seg { display:flex; align-items:center; gap:8px; padding:0 8px 0 0; cursor:pointer; }
.seg.on { cursor:default; }
.segname { flex:none; align-self:stretch; display:flex; align-items:center; padding:0 0 0 12px; font:inherit; color:inherit; background:none; border:0; cursor:pointer; white-space:nowrap; }
.seg.on .segname { cursor:default; }

/* Badges: initials in the project's hue; the mic's wears its green bar. */
.track { position:relative; flex:none; display:flex; align-items:center; gap:var(--bgap); width:var(--track); }
.off { opacity:.35; pointer-events:none; }
.member { position:relative; flex:none; width:var(--badge); height:var(--badge); box-sizing:border-box; border-radius:5px; font:700 9px/var(--badge) var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); cursor:default; }
.member.mic::after { content:""; position:absolute; left:5px; right:5px; bottom:-5px; height:3px; border-radius:2px; background:var(--green); }
/* Heard because of the mic, not in the set: an outline, not a filled badge. */
.member.guest { line-height:calc(var(--badge) - 2px); color:var(--ink); background:transparent; border:1px dashed hsl(var(--hue, 0) 45% 50%); }
.member.more { color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); line-height:calc(var(--badge) - 2px); font-weight:600; }
.member.empty { background:none; border:1px dashed var(--line-strong); }
.unstage { position:absolute; top:-6px; right:-6px; display:none; width:14px; height:14px; padding:0; box-sizing:border-box; font:9px/12px var(--sans); color:var(--muted); background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:50%; cursor:pointer; }
.member:hover .unstage, .member:focus-within .unstage { display:block; }
.unstage:hover, .unstage:focus-visible { color:var(--cyan); border-color:var(--cyan); }
.addone { flex:none; width:var(--badge); height:var(--badge); padding:0; box-sizing:border-box; font:600 14px/1 var(--sans); color:var(--muted); background:none; border:1px dashed var(--line-strong); border-radius:5px; cursor:pointer; }
.addone:hover:not(:disabled), .addone[aria-expanded="true"] { color:var(--cyan); border-color:var(--cyan); }
.addone:disabled { cursor:default; }
.divider { flex:none; width:1px; height:calc(var(--badge) - 4px); margin:0 calc((var(--divider) - 1px) / 2 - var(--bgap)); background:var(--line); visibility:hidden; }
.divider.shown { visibility:visible; }
.guestslot { flex:none; display:flex; width:var(--badge); }

/* E1: the badges inside the segment, after the name. */
.p-in-segment .track { margin-right:2px; }

/* E2: overlapping faces, a count and a caret; the members open on a click. */
/* Earlier faces lie on top, so each later one keeps its right half. */
.faces { flex:none; display:flex; align-items:center; width:var(--stack); }
.faces .member { box-shadow:0 0 0 2px var(--panel-solid); }
.seg.on .faces .member { box-shadow:0 0 0 2px var(--surface-hover); }
.faces .member + .member { margin-left:calc(0px - var(--overlap)); text-indent:calc(var(--overlap) / 2 + 1px); }
.faces .count { flex:none; padding-left:5px; font:600 11px var(--sans); font-variant-numeric:tabular-nums; color:var(--muted); }
.faces.off + .guestslot { opacity:.35; }
.caret { flex:none; width:10px; font-size:10px; color:var(--muted); visibility:hidden; }
.caret.shown { visibility:visible; }

/* E3: the switch stays a switch; a tray hangs from the middle segment. */
.p-under .seg { flex-direction:column; align-items:stretch; gap:0; padding:0; height:auto; background:none; border:0; }
.p-under .seg .segname { justify-content:center; height:var(--segment-h); padding:0 12px; box-sizing:border-box; border-radius:0; background:var(--panel-solid); border:1px solid var(--line-strong); }
.p-under .seg.on .segname { position:relative; z-index:1; background:var(--surface-hover); border-color:var(--cyan); }
.p-under .seg:not(.on):hover .segname { color:var(--ink); }
.tray { display:flex; justify-content:center; padding:7px 8px 8px; margin-top:-1px; box-sizing:border-box; background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:0 0 7px 7px; }
.tray.on { border-color:var(--cyan); background:color-mix(in srgb, var(--cyan) 6%, var(--panel-solid)); }

/* E4: two lines inside the segment - the name, then the small badges. */
.p-two-line .seg { flex-direction:column; align-items:stretch; justify-content:center; gap:2px; padding:0 8px 6px; }
.p-two-line .segname { align-self:center; padding:0; font-size:12px; line-height:13px; }
.p-two-line .member { font-size:8px; border-radius:4px; }
.p-two-line .member.mic::after { left:4px; right:4px; bottom:-3px; height:2px; }
.p-two-line .addone { font-size:12px; border-radius:4px; }
.p-two-line .unstage { top:-5px; right:-5px; width:12px; height:12px; font-size:8px; line-height:10px; }

/* The popover: an overlay (overlay, don't push), solid and shadowed. */
.pop { position:absolute; top:calc(100% + 6px); left:calc(var(--segment) + 8px); z-index:30; width:var(--picker); padding:6px; box-sizing:border-box; display:flex; flex-direction:column; gap:2px; background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:8px; box-shadow:0 8px 24px rgba(0,0,0,.35); }
.pophead { margin:0; padding:2px 6px 4px; font-size:9px; letter-spacing:.08em; text-transform:uppercase; color:var(--muted); }
.pophead.split { margin-top:4px; padding-top:8px; border-top:1px solid var(--line); }
.poprow { display:grid; grid-template-columns:18px minmax(0,1fr) auto; align-items:center; gap:8px; height:30px; padding:0 6px; font:13px var(--sans); color:var(--ink); }
.minibadge { position:relative; width:18px; height:18px; box-sizing:border-box; border-radius:4px; font:700 8px/18px var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.minibadge.mic::after { content:""; position:absolute; left:4px; right:4px; bottom:-4px; height:2px; border-radius:2px; background:var(--green); }
.minibadge.guest { line-height:16px; color:var(--ink); background:transparent; border:1px dashed hsl(var(--hue, 0) 45% 50%); }
.via { color:var(--muted); font-size:11px; }
.popx { width:20px; height:20px; padding:0; font:10px var(--sans); color:var(--muted); background:none; border:1px solid transparent; border-radius:50%; cursor:pointer; }
.popx:hover, .popx:focus-visible { color:var(--cyan); border-color:var(--cyan); outline:none; }
.popadd { height:22px; padding:0 8px; font:600 11px var(--sans); color:var(--cyan); background:none; border:1px solid var(--cyan); border-radius:5px; cursor:pointer; white-space:nowrap; }
.popadd:hover, .popadd:focus-visible { color:var(--ink); background:var(--surface-hover); }
.pickrow { display:grid; grid-template-columns:12px minmax(0,1fr) 22px; align-items:center; gap:8px; height:28px; padding:0 6px; font:13px var(--sans); text-align:left; color:var(--ink); background:none; border:0; border-radius:5px; cursor:pointer; }
.pickrow:hover:not(:disabled), .pickrow:focus-visible { background:var(--surface-hover); outline:none; }
.pickrow:disabled { color:var(--faint); cursor:default; }
.projbadge { width:12px; height:12px; border-radius:3px; font:700 8px/12px var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.clip { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
.pickcount { justify-self:end; font:600 11px var(--sans); font-variant-numeric:tabular-nums; color:var(--waiting); }
.pickmute { justify-self:end; width:13px; height:13px; color:var(--red); }
.popempty { margin:0; padding:6px; font-size:11px; color:var(--muted); }
</style>
