<script setup lang="ts">
import type { StatusKind } from "./bubbleStatus";
import VoiceAvatar from "./VoiceAvatar.vue";
import { computed, ref } from "vue";
import { parseBlocks } from "./richText";

const props = withDefaults(
  defineProps<{
    side: "left" | "right";
    accent: "amber" | "violet" | "cyan";
    who: string;
    text: string;
    statusKind: StatusKind;
    statusLabel: string;
    time: string;
    /** The full date and time, shown on hover (the bubble shows a relative time). */
    timeTitle?: string;
    /** A long message shown folded: this line is its header, the full text unfolds on click. */
    summary?: string;
    /** A short tag after the name, e.g. "Part 1 · continues…" (#38). */
    tag?: string;
    /** A message told in parts, stacked under this one header: each part's
     * label and words, in place of `text` (#38). */
    sections?: { label: string; text: string }[];
    cost?: string;
    detail?: string;
    notice?: string;
    live?: boolean;
    pending?: boolean;
    replayable?: boolean;
    cancelable?: boolean;
    playing?: boolean;
    /** Playback is paused mid-utterance (only meaningful while playing). */
    paused?: boolean;
    /** Who is talking, structurally: "agent" is Claude itself, "guest" is
     * any named persona speaking through it (viewers, subagents) - a
     * clearly different surface so guests never read as Claude's words. */
    variant?: "agent" | "guest";
    /** Guest palette: chat platforms carry their brand color. */
    tint?: "green" | "purple" | "red";
    /** Companion mode (#28): text only - no header, no footer, tighter
     * padding. The SAME component everywhere a message renders. */
    compact?: boolean;
    /** Voice identity shared with the voice picker and companion. */
    voice?: string;
  }>(),
  {
    cost: "—",
    detail: "",
    notice: "",
    live: false,
    pending: false,
    replayable: false,
    cancelable: false,
    playing: false,
    paused: false,
    variant: "agent",
    tint: "green",
    compact: false,
  },
);

defineEmits<{ replay: []; cancel: []; pause: []; skip: [] }>();

/* The ✕ has one fixed slot, just left of the time (#27): it never slides
   while the status label changes under it (RECORDING → TRANSCRIBING →
   AWAITING), the time stays flush right with or without it, and its hit
   area overlaps the header row instead of growing it. Nothing is reserved
   at rest: a delivered card has no slot. */
const CANCEL_SLOT_PX = 28;
const HEADER_ROW_PX = 18;
const geometry = { "--cancel-slot": `${CANCEL_SLOT_PX}px`, "--head-row": `${HEADER_ROW_PX}px` };

/* Markup is parsed into tokens and rendered as text nodes - never v-html.
   Bubbles carry chat messages from strangers. */
const blocks = computed(() => parseBlocks(props.text ?? ""));
const sectionBlocks = computed(() => props.sections?.map((s) => ({ label: s.label, blocks: parseBlocks(s.text) })));
const unfolded = ref(false);
const TAGS = { text: "span", bold: "strong", italic: "em", code: "code" } as const;
const tagOf = (kind: keyof typeof TAGS) => TAGS[kind];

</script>

<template>
  <div class="msg" :class="[`side-${side}`, `accent-${accent}`, `variant-${variant}`, `tint-${tint}`, { withportrait: !!voice, compact }]" :style="geometry">
    <VoiceAvatar v-if="voice" class="portrait" :voice="voice" />
    <div class="mbody">
    <div v-if="!compact" class="mhead">
      <span class="who">{{ who }}</span>
      <span v-if="tag" class="parttag">{{ tag }}</span>
      <span class="st" :class="statusKind">{{ statusLabel }}</span>
      <!-- Idle: one replay affordance. Playing: transport controls -
           pause/resume toggles in place, skip is a separate, final action
           (design review: merging them into one button hides "skip" exactly
           when the listener is overwhelmed and needs it most). -->
      <button
        v-if="replayable && !playing"
        class="replay"
        title="Play this message again"
        @click="$emit('replay')"
      >↻ ▶</button>
      <template v-if="playing">
        <button
          class="replay playing"
          :title="paused ? 'Resume playback' : 'Pause playback'"
          @click="$emit('pause')"
        >{{ paused ? "▶" : "⏸" }}</button>
        <button
          class="replay skip"
          title="Skip the rest of this message"
          @click="$emit('skip')"
        >⏭</button>
      </template>
      <span v-if="live" class="livebars"><i /><i /><i /><i /><i /></span>
      <span v-if="cancelable" class="cancelslot">
        <button
          class="cancel"
          title="Cancel this message: the agent never gets it"
          aria-label="Cancel this message"
          @click="$emit('cancel')"
        >✕</button>
      </span>
      <span class="tm" :title="timeTitle || undefined">{{ time }}</span>
    </div>
    <div v-if="compact" class="compact-label"><span>{{ who || (side === 'left' ? 'You' : 'Agent') }}</span><span v-if="statusLabel && statusKind !== 'done'" class="st" :class="statusKind">{{ statusLabel }}</span></div>
    <div v-if="notice" class="delivery-notice" role="status">{{ notice }}</div>
    <button v-if="summary" type="button" class="fold" :aria-expanded="unfolded" :title="unfolded ? 'Fold the message' : 'Show the full message'" @click="unfolded = !unfolded">
      <span class="fold-mark" aria-hidden="true">{{ unfolded ? "▾" : "▸" }}</span><span class="fold-title">{{ summary }}</span>
    </button>
    <template v-if="sectionBlocks">
      <div v-for="(sec, si) in sectionBlocks" :key="si" class="txt partsec">
        <div class="partname">{{ sec.label }}</div>
        <template v-for="(b, bi) in sec.blocks" :key="bi">
          <ul v-if="b.kind === 'ul'" class="md-ul">
            <li v-for="(item, ii) in b.items" :key="ii"><component v-for="(sp, spi) in item" :key="spi" :is="tagOf(sp.kind)">{{ sp.text }}</component></li>
          </ul>
          <p v-else class="md-p"><component v-for="(sp, spi) in b.spans" :key="spi" :is="tagOf(sp.kind)">{{ sp.text }}</component></p>
        </template>
      </div>
    </template>
    <div v-else-if="!summary || unfolded" class="txt" :class="{ pending, unfolded: summary }">
      <template v-for="(b, bi) in blocks" :key="bi">
        <ul v-if="b.kind === 'ul'" class="md-ul">
          <li v-for="(item, ii) in b.items" :key="ii"><component v-for="(sp, si) in item" :key="si" :is="tagOf(sp.kind)">{{ sp.text }}</component><span v-if="live && bi === blocks.length - 1 && ii === b.items.length - 1" class="caret" /></li>
        </ul>
        <p v-else class="md-p"><component v-for="(sp, si) in b.spans" :key="si" :is="tagOf(sp.kind)">{{ sp.text }}</component><span v-if="live && bi === blocks.length - 1" class="caret" /></p>
      </template>
      <span v-if="live && !blocks.length" class="caret" />
    </div>
    <div v-if="!compact" class="mfoot">
      <span>{{ detail }}</span>
      <span class="cost">{{ cost }}</span>
    </div>
    </div>
  </div>
</template>

<style scoped>

.msg { position:relative; max-width:92%; border:1px solid var(--line); border-radius:12px; padding:14px 16px; --message-surface:var(--bg1); background:var(--message-surface); --accent:var(--cyan); }
.msg.withportrait { display:flex; align-items:flex-start; gap:12px; }
.mbody { min-width:0; flex:1; }
.portrait { flex:none; }
.accent-amber { --accent:var(--amber); }
.accent-violet { --accent:var(--agent-name); }
/* Each speaker's bubble is the theme's: its surface and edge, and inside it
   that speaker's own ink and meaning shades (--you-* / --agent-*). On a
   tinted bubble those are the page's; on a paper or solid one the theme
   computes them to read on the fill (src/theme/tokens.ts). */
.side-left {
  align-self:flex-start; border-top-left-radius:4px;
  --message-surface:var(--accent-surface); border-color:var(--accent-border);
  --ink:var(--you-ink); --muted:var(--you-muted); --amber:var(--you-name);
  --surface-hover:var(--you-chip); --line:var(--you-rule); --line-strong:var(--you-rule);
  --cyan:var(--you-cyan); --cyan-hi:var(--you-cyan); --green:var(--you-green); --red:var(--you-red);
  --violet:var(--you-violet); --warning:var(--you-warning);
}
.side-right { align-self:flex-end; border-top-right-radius:4px; --message-surface:var(--agent-surface); border-color:var(--agent-border); }
.side-right:not(.variant-guest) {
  --ink:var(--agent-ink); --muted:var(--agent-muted);
  --surface-hover:var(--agent-chip); --line:var(--agent-rule); --line-strong:var(--agent-rule);
  --cyan:var(--agent-cyan); --cyan-hi:var(--agent-cyan); --green:var(--agent-green); --red:var(--agent-red);
  --violet:var(--agent-violet); --warning:var(--agent-warning);
}
/* A guest (a viewer, a subagent) speaks through the agent but is not it: a
   tint of its platform's colour on the page's own bubble, the page's ink. */
.variant-guest { --accent:var(--green); border-left:3px solid var(--accent); --message-surface:color-mix(in srgb, var(--green) 8%, var(--bg1)); }
.variant-guest.tint-purple { --accent:var(--violet); --message-surface:color-mix(in srgb, var(--violet) 8%, var(--bg1)); }
.variant-guest.tint-red { --accent:var(--red); --message-surface:color-mix(in srgb, var(--red) 8%, var(--bg1)); }
.mhead { display:flex; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:8px; }
.who { font-size:12px; font-weight:600; color:var(--accent); }
.st { font-size:10px; font-weight:500; padding:2px 6px; border-radius:4px; background:var(--surface-hover); color:var(--muted); }
.st.done { color:var(--green); }
.st.work { color:var(--cyan); }
.st.rec { color:var(--amber); }
.st.spoken { color:var(--violet); }
.st.fail { color:var(--red); }
.st.warn { color:var(--warning); background:color-mix(in srgb, var(--warning) 12%, transparent); }
.replay, .cancel { color:var(--muted); background:transparent; border:1px solid var(--line); font-size:12px; padding:3px 7px; min-height:28px; }
.replay:hover, .cancel:hover { color:var(--ink); background:var(--surface-hover); border-color:var(--line-strong); }
.replay.playing { color:var(--amber); }
.replay.skip:hover, .cancel:hover { color:var(--red); }
/* The slot takes the free space, so the time after it keeps its flush-right place. */
.cancelslot { flex:none; margin-left:auto; display:inline-flex; align-items:center; justify-content:center; width:var(--cancel-slot); height:var(--head-row); }
.cancelslot + .tm { margin-left:0; }
.cancel { width:var(--cancel-slot); height:var(--cancel-slot); min-height:0; padding:0; margin-block:calc((var(--head-row) - var(--cancel-slot)) / 2); }
.tm { margin-left:auto; font-size:10px; color:var(--muted); font-variant-numeric:tabular-nums; }
.delivery-notice { border:1px solid color-mix(in srgb, var(--warning) 65%, transparent); border-left:3px solid var(--warning); background:color-mix(in srgb, var(--warning) 6%, transparent); border-radius:6px; padding:10px 12px; margin:8px 0 12px; color:var(--ink); font:13px/1.5 var(--sans); overflow-wrap:anywhere; }
.txt { font:14px/1.65 var(--sans); color:var(--ink); overflow-wrap:anywhere; }
/* A folded message: its header is one or two lines of what it asks; the full text unfolds below. */
.fold { display:flex; align-items:baseline; gap:6px; width:100%; padding:0; border:0; background:none; text-align:left; font:14px/1.65 var(--sans); color:var(--ink); cursor:pointer; }
.fold:hover .fold-title { color:var(--cyan-hi); }
.fold:focus-visible { outline:2px solid var(--cyan); outline-offset:2px; border-radius:4px; }
.fold-mark { flex:none; color:var(--muted); font-size:11px; }
.fold-title { min-width:0; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.fold[aria-expanded="true"] .fold-title { display:block; }
.txt.unfolded { margin-top:8px; padding-top:8px; border-top:1px solid var(--line); color:var(--muted); font-size:13px; }
/* Paragraphs and lists now carry the spacing, so pre-wrap would double it.
   Line breaks inside a paragraph are still honoured. */
.md-p { margin:0; white-space:pre-wrap; }
.md-p + .md-p, .md-ul + .md-p, .md-p + .md-ul { margin-top:.6em; }
.md-ul { margin:0; padding-left:1.15em; }
.md-ul li { margin:.15em 0; }
.txt strong { font-weight:650; color:var(--ink); }
.txt em { font-style:italic; }
.txt code { font:0.92em var(--mono); background:var(--surface-hover); padding:.1em .35em; border-radius:4px; }
.txt.pending { color:var(--muted); }
/* A message in parts: one header, each part under a quiet label, a hairline between. */
.parttag { font-size:10px; color:var(--muted); }
.partname { font-size:10px; font-weight:600; color:var(--muted); margin-bottom:2px; }
.partsec + .partsec { margin-top:10px; padding-top:10px; border-top:1px solid var(--line); }
.mfoot { display:flex; flex-wrap:wrap; gap:8px; font:10px/1.5 var(--mono); color:var(--muted); margin-top:10px; }
.cost { margin-left:auto; }
.compact { padding:9px 12px; max-width:94%; }
.compact .txt { font-size:13px; line-height:1.55; }
.compact-label { display:flex; align-items:center; gap:8px; margin-bottom:3px; color:var(--accent); font-size:10px; font-weight:600; }
.compact-label .st { font-weight:400; }
.caret { display:inline-block; width:2px; height:14px; background:var(--amber); margin-left:3px; vertical-align:-2px; animation:blink 1s step-end infinite; }
.livebars { display:inline-flex; align-items:center; height:12px; gap:2px; }
.livebars i { width:2px; height:8px; background:var(--amber); animation:eq .7s ease-in-out infinite; }
.livebars i:nth-child(2n) { height:12px; animation-delay:.2s; }
@keyframes blink { 50% { opacity:0; } }
@keyframes eq { 50% { transform:scaleY(.4); } }
@media (max-width:600px) { .msg { max-width:100%; padding:12px; } .mfoot { font-size:10px; } }

</style>
