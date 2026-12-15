<script setup lang="ts">
// One conversation row, a mock of the AgentTabs row (Ledger grid: lead |
// text | meta, 48px, the mic as a green bar). Lab/WhoYouHear only.
import { projectHue } from "../../components/tabDetails";
import type { RowView } from "./rowView";

defineProps<{ row: RowView }>();
const emit = defineEmits<{
  select: [];
  talk: [];
  toggle: [];
  action: [id: string];
  dragstart: [];
  dragend: [];
}>();
</script>

<template>
  <button
    type="button" class="tab"
    :class="{ mic: row.mic, viewing: row.viewing, quiet: row.quiet, toggles: !!row.leadToggle }"
    :draggable="row.draggable"
    :title="`${row.conv.label} · ${row.glyph.title}`"
    @click="emit('select')"
    @dragstart="emit('dragstart')"
    @dragend="emit('dragend')"
  >
    <span class="lead statusslot">
      <span class="rest">
        <span v-if="row.glyph.kind === 'mutecount'" class="mutecount">{{ row.glyph.n }}</span>
        <svg v-else-if="row.glyph.kind === 'mutespk'" class="spk mutespk" viewBox="0 0 14 14" aria-label="muted">
          <path d="M2 5.2 L5 5.2 L8.2 2.6 L8.2 11.4 L5 8.8 L2 8.8 Z" fill="currentColor" />
          <line x1="10" y1="5" x2="13" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          <line x1="13" y1="5" x2="10" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
        <span v-else-if="row.glyph.kind === 'eq'" class="eq" aria-label="speaking"><i /><i /><i /></span>
        <span v-else-if="row.glyph.kind === 'next'" class="eq next" aria-label="up next"><i /><i /><i /></span>
        <span v-else-if="row.glyph.kind === 'count'" class="waitcount">{{ row.glyph.n }}</span>
        <svg v-else-if="row.glyph.kind === 'heard'" class="spk heard" viewBox="0 0 14 14" aria-label="heard">
          <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" fill="currentColor" />
          <path d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
        </svg>
      </span>
      <!-- B: the lead slot is the switch. Pointed at, it shows what a click does. -->
      <span
        v-if="row.leadToggle" class="toggle" :class="{ on: row.leadToggle.on }" role="button" tabindex="0"
        :title="row.leadToggle.title" :aria-pressed="row.leadToggle.on"
        @click.stop="emit('toggle')" @keydown.enter.stop.prevent="emit('toggle')" @keydown.space.stop.prevent="emit('toggle')"
      >
        <svg class="spk" viewBox="0 0 14 14" aria-hidden="true">
          <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" />
          <path d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" class="waves" />
        </svg>
      </span>
    </span>
    <span class="tab-label">
      <span v-if="row.badge" class="minibadge" :style="{ '--hue': projectHue(row.conv.project) }" aria-hidden="true">{{ row.conv.project.charAt(0).toUpperCase() }}</span>
      <span class="clip">{{ row.conv.label }}</span>
    </span>
    <span class="meta waited">{{ row.waited }}</span>
    <span class="where">
      <svg class="branch-icon" viewBox="0 0 16 16" aria-hidden="true"><circle cx="4.5" cy="3.5" r="1.6" /><circle cx="4.5" cy="12.5" r="1.6" /><circle cx="11.5" cy="5.5" r="1.6" /><path d="M4.5 5.1v5.8M11.5 7.1c0 2.4-2.2 3-5.4 4" /></svg>
      <span class="clip">{{ row.badge ? `${row.conv.project} · ${row.conv.branch}` : row.conv.branch }}</span>
    </span>
    <span class="actions">
      <kbd class="shortcut" :title="`Hotkey ${row.conv.key} talks to this conversation`" @click.stop="emit('talk')">{{ row.conv.key }}</kbd>
      <span
        v-if="!row.mic && row.talkHere !== false" class="act" role="button" tabindex="0" title="Move the mic here"
        @click.stop="emit('talk')" @keydown.enter.stop.prevent="emit('talk')"
      >Talk here</span>
      <span
        v-for="action in row.actions" :key="action.id" class="act" role="button" tabindex="0" :title="action.title"
        @click.stop="emit('action', action.id)" @keydown.enter.stop.prevent="emit('action', action.id)"
      >{{ action.label }}</span>
    </span>
  </button>
</template>

<style scoped>
.tab { position:relative; display:grid; grid-template-columns:var(--lead) minmax(0,1fr) var(--meta); column-gap:var(--gap); padding:0 var(--padX); box-sizing:border-box; width:100%; min-width:0; flex:none; height:var(--row); grid-template-rows:18px 15px; row-gap:3px; align-content:center; font:13px/18px var(--sans); text-align:left; color:var(--ink); border:0; border-radius:6px; background:transparent; cursor:pointer; }
.tab:hover, .tab:focus-within { background:var(--row-hover); }
.tab.viewing { background:var(--surface-hover); }
.tab.mic::before { content:""; position:absolute; left:2px; top:12px; bottom:12px; width:3px; border-radius:2px; background:var(--green); }
.tab[draggable="true"] { cursor:grab; }
.lead { display:flex; align-items:center; justify-content:center; width:var(--lead); }
.statusslot { grid-row:1; grid-column:1; height:18px; position:relative; }
.rest { display:flex; align-items:center; justify-content:center; }
.tab-label { grid-row:1; grid-column:2; display:flex; align-items:center; gap:6px; min-width:0; }
.clip { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
/* Not heard now: quieter, never red - nobody muted it, it only waits. */
.tab.quiet .tab-label { color:var(--muted); }
.meta { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.waited { grid-row:1; grid-column:3; font-size:11px; color:var(--waiting); }
.where { grid-row:2; grid-column:2 / 4; display:flex; align-items:center; gap:5px; min-width:0; font:11px/15px var(--mono, monospace); color:var(--muted); }
.branch-icon { flex:none; width:11px; height:11px; fill:none; stroke:currentColor; stroke-width:1.4; stroke-linecap:round; }
.minibadge { flex:none; width:12px; height:12px; border-radius:3px; font:700 8px/12px var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }

/* Status glyphs, one slot - the AgentTabs ladder plus "heard" and "up next". */
.spk { width:13px; height:13px; }
.mutecount, .waitcount { font:600 11px var(--sans); font-variant-numeric:tabular-nums; }
.mutecount, .mutespk { color:var(--red); }
.waitcount { color:var(--waiting); }
.heard { color:var(--cyan); }
.eq { height:12px; display:flex; gap:2px; align-items:center; }
.eq i { width:2px; height:9px; background:var(--green); animation:eq 1s ease-in-out infinite; }
.eq i:nth-child(2) { height:13px; animation-delay:.2s; }
/* Up next: the speaking glyph, still and dim - in line, not on air. */
.eq.next i { animation:none; opacity:.4; }

/* B's switch sits over the glyph and shows only when the row is pointed at:
   hollow = "hear this too", lit = "stop hearing it". */
.toggle { position:absolute; inset:0; display:none; align-items:center; justify-content:center; cursor:pointer; color:var(--muted); }
.toggle .spk path { fill:none; stroke:currentColor; stroke-width:1.2; stroke-linejoin:round; stroke-linecap:round; }
.toggle.on { color:var(--cyan); }
.toggle.on .spk path:first-child { fill:currentColor; }
.toggle:hover { color:var(--cyan); }
.toggle.on:hover { opacity:.6; }
.tab.toggles:hover .toggle, .tab.toggles:focus-within .toggle { display:flex; }
.tab.toggles:hover .rest, .tab.toggles:focus-within .rest { visibility:hidden; }

/* Hover actions: one cluster over the end of the title line. */
.actions { grid-row:1; grid-column:2 / 4; justify-self:end; z-index:1; height:18px; display:flex; align-items:center; gap:8px; padding-left:20px; background:linear-gradient(to right, transparent, var(--row-hover) 18px); opacity:0; pointer-events:none; }
.tab.viewing .actions { background:linear-gradient(to right, transparent, var(--surface-hover) 18px); }
.tab:hover .actions, .tab:focus-within .actions { opacity:1; pointer-events:auto; }
.tab:hover .waited, .tab:focus-within .waited { visibility:hidden; }
.shortcut { flex:none; min-width:30px; height:18px; padding:0 4px; box-sizing:border-box; font:10px/14px var(--mono, monospace); color:var(--muted); text-align:center; background:var(--panel-solid); border:1px solid var(--line-strong); border-bottom-width:2px; border-radius:4px; cursor:pointer; }
.shortcut:hover { color:var(--cyan); border-color:var(--cyan); }
.act { font-size:11px; line-height:18px; color:var(--muted); white-space:nowrap; cursor:pointer; }
.act:hover, .act:focus-visible { color:var(--cyan); }
@keyframes eq { 50% { transform:scaleY(.5); } }
@media (prefers-reduced-motion: reduce) { .eq i { animation:none; } }
</style>
