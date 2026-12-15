<script setup lang="ts">
// Lab/WhoYouHear, variant D: a stub of the open conversation. Its header
// says, in Stage mode, why you hear it - the mic or the stage - and offers
// the way on or off the stage. The log is placeholder bars.
import { computed } from "vue";
import { projectHue } from "../../components/tabDetails";
import { CONVERSATIONS } from "./fixtures";
import { heardBecause, type World } from "./model";
import { STAGE, inSetLine, viaMicLine, type ModeName } from "./names";

const props = withDefaults(defineProps<{ world: World; id: string; name?: ModeName }>(), { name: () => STAGE });
const emit = defineEmits<{ bring: []; leave: [] }>();

// Geometry: the stage line keeps its height in every mode (fixed-slot rule).
const STAGE_LINE_PX = 34;
const BUBBLES = [72, 54, 64, 38]; // placeholder widths, % of the log

const conv = computed(() => CONVERSATIONS.find((c) => c.id === props.id)!);
const because = computed(() => heardBecause(props.world, props.id));
const line = computed(() => {
  if (props.world.mode !== "stage") return null;
  if (props.world.muted.includes(props.id)) return "handmuted";
  return because.value === "mic" ? "offstage" : "onstage";
});
</script>

<template>
  <section class="pane" :style="{ '--stageline': `${STAGE_LINE_PX}px` }" :aria-label="conv.label">
    <header class="panehead">
      <div class="paneid">
        <span class="minibadge" :style="{ '--hue': projectHue(conv.project) }" aria-hidden="true">{{ conv.project.charAt(0).toUpperCase() }}</span>
        <span class="panename">{{ conv.label }}</span>
        <span class="panewhere">{{ conv.project }} · {{ conv.branch }}</span>
      </div>
      <div class="stageline" :class="line ?? ''">
        <template v-if="line === 'offstage'">
          <span class="micmark" aria-hidden="true" />
          <span class="why">{{ viaMicLine(name) }}</span>
          <button type="button" class="join" title="Keep hearing it after the mic moves on" @click="emit('bring')">
            <svg class="spk" viewBox="0 0 14 14" aria-hidden="true">
              <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" fill="currentColor" />
              <path d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            </svg>
            {{ name.add }}
          </button>
        </template>
        <template v-else-if="line === 'onstage'">
          <svg class="spk lit" viewBox="0 0 14 14" aria-hidden="true">
            <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" fill="currentColor" />
            <path d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          </svg>
          <span class="why">{{ inSetLine(name) }}</span>
          <button type="button" class="unjoin" title="Hear it only while the mic is here" @click="emit('leave')">{{ name.remove }}</button>
        </template>
        <template v-else-if="line === 'handmuted'">
          <svg class="spk red" viewBox="0 0 14 14" aria-hidden="true">
            <path d="M2 5.2 L5 5.2 L8.2 2.6 L8.2 11.4 L5 8.8 L2 8.8 Z" fill="currentColor" />
            <line x1="10" y1="5" x2="13" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            <line x1="13" y1="5" x2="10" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          </svg>
          <span class="why">Muted · silent in every mode</span>
        </template>
      </div>
    </header>
    <div class="panelog" aria-hidden="true">
      <span v-for="(width, index) in BUBBLES" :key="index" class="bubble" :class="{ you: index % 2 === 1 }" :style="{ width: `${width}%` }" />
    </div>
  </section>
</template>

<style scoped>
.pane { display:flex; flex-direction:column; min-width:0; border:1px solid var(--line); border-radius:10px; background:var(--bg1); overflow:hidden; }
.panehead { padding:10px 14px 8px; border-bottom:1px solid var(--line); }
.paneid { display:flex; align-items:baseline; gap:8px; min-width:0; }
.minibadge { flex:none; align-self:center; width:14px; height:14px; border-radius:4px; font:700 9px/14px var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.panename { flex:none; font:600 14px var(--sans); color:var(--ink); }
.panewhere { min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font:11px var(--mono, monospace); color:var(--muted); }

/* Why you hear it, in Stage mode. One line, fixed height. */
.stageline { display:flex; align-items:center; gap:8px; height:var(--stageline); margin-top:8px; padding:0 4px 0 10px; box-sizing:border-box; border-radius:7px; font-size:12px; color:var(--muted); }
.stageline.offstage { border:1px solid color-mix(in srgb, var(--cyan) 45%, transparent); background:color-mix(in srgb, var(--cyan) 6%, transparent); }
.why { flex:1; min-width:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.stageline.onstage .why { color:var(--cyan); }
.stageline.handmuted .why { color:var(--red); }
/* The mic: the same green bar as its row and its header badge. */
.micmark { flex:none; width:3px; height:14px; border-radius:2px; background:var(--green); }
.spk { flex:none; width:13px; height:13px; }
.spk.lit { color:var(--cyan); }
.spk.red { color:var(--red); }
.join { flex:none; display:inline-flex; align-items:center; gap:6px; height:26px; padding:0 10px; font:600 12px var(--sans); color:var(--cyan); background:var(--panel-solid); border:1px solid var(--cyan); border-radius:6px; cursor:pointer; }
.join:hover, .join:focus-visible { color:var(--ink); background:var(--surface-hover); }
.unjoin { flex:none; padding:0 6px; font:11px var(--sans); color:var(--muted); background:none; border:0; cursor:pointer; }
.unjoin:hover, .unjoin:focus-visible { color:var(--cyan); }

.panelog { flex:1; display:flex; flex-direction:column; gap:10px; padding:16px 14px; }
.bubble { height:30px; border-radius:10px; background:var(--panel-solid); }
.bubble.you { align-self:flex-end; background:var(--surface-hover); }
</style>
