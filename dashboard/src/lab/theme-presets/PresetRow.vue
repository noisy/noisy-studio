<script setup lang="ts">
/** One preset of Lab/ThemePresets on one row, wearing its own theme: what
 *  it is, its palette, then the same moment on every surface a theme has to
 *  carry - the conversation (your bubbles and the agent's), the list with
 *  its waiting counts, the rail's Audio settings, and the widget, opaque and
 *  see-through over a desktop that is white on the left and black on the
 *  right (the two cases the contrast checks judge).
 *
 *  With `before`, the row wears that frozen paint instead: the preset as it
 *  was before the review (before.ts), for the BeforeAfter board. */
import { computed } from "vue";
import AgentTabs from "../../components/AgentTabs.vue";
import Companion, { type CompanionAgent, type CompanionMessage } from "../../components/Companion.vue";
import ConversationLog from "../../components/ConversationLog.vue";
import RailSettings from "../../components/RailSettings.vue";
import { BASES, type BaseId } from "../../theme/bases";
import { presetById } from "../../theme/presets";
import { themeStyle } from "../../theme/tokens";
import { DEVICES, FEED, MINI_LIST_ARGS, RAIL_STATUS } from "../../storybook/themeShowcase.fixture";
import type { Before } from "./before";
import { INSPIRATION } from "./newPresets";

const props = defineProps<{ theme: BaseId; before?: Before }>();

/** Your words, the agent speaking, you speaking again. */
const CONVERSATION = [FEED[0], FEED[3], FEED[4]];
const WIDGET_FEED: CompanionMessage[] = [
  { id: 1, role: "user", text: "Is the release build green?" },
  { id: 2, role: "claude", text: "Green. Two tests were flaky; I pinned their seeds." },
];
const WIDGET_AGENTS: CompanionAgent[] = [
  { name: "api-service", voice: "lux", active: true },
  { name: "acme-web", voice: "eve", waiting: 2 },
];
const WIDGET_HEIGHT_PX = 150;
/** Tall enough for both bubbles above the hidden bar. */
const SEE_THROUGH_WINDOW_PX = 260;

const preset = computed(() => presetById(props.theme)!);
const base = computed(() => BASES[props.theme]);
const style = computed(() => props.before?.style ?? themeStyle(preset.value.values));
const v = (side: "you" | "agent") => preset.value.values[side];
const values = computed(() => props.before?.values
  ?? `${v("you").accent} ${v("you").bubble} ${v("you").strength} / ${v("agent").accent} ${v("agent").bubble} ${v("agent").strength}`);
const inspiration = computed(() => INSPIRATION[props.theme]);
const CHIPS = [
  ["--bg0", "page"], ["--panel", "panel"], ["--accent-surface", "you"], ["--agent-surface", "agent"],
  ["--brand-accent", "your accent"], ["--agent-accent", "its accent"], ["--cyan", "chrome"],
] as const;
const MEANING_DOTS = ["--waiting", "--red", "--green", "--violet"] as const;
</script>

<template>
  <div class="theme-scope preset-row" :class="{ before }" :style="style" :data-theme-tone="style.colorScheme">
    <div class="about">
      <h2>{{ preset.name }}<span v-if="before" class="when">before</span></h2>
      <p class="tone">{{ base.label }}<template v-if="inspiration"> · after {{ inspiration }}</template></p>
      <p v-if="!before" class="idea">{{ preset.idea }}</p>
      <p class="values" title="Your side / the agent's: accent, bubble style, strength">{{ values }}</p>
      <div class="chips">
        <span v-for="[token, label] in CHIPS" :key="token" class="chip" :title="`${token} ${style[token]}`">
          <i :style="{ background: `var(${token})` }" />{{ label }}
        </span>
      </div>
      <div class="meanings" aria-label="Meaning colours">
        <i v-for="token in MEANING_DOTS" :key="token" :style="{ background: `var(${token})` }" :title="token" />
        <span>waiting · mute · speaking · thinking</span>
      </div>
    </div>
    <div class="cell convo"><ConversationLog :utterances="CONVERSATION" :playing-id="4" /></div>
    <div class="cell list"><AgentTabs v-bind="MINI_LIST_ARGS" :viewed="MINI_LIST_ARGS.viewed" /></div>
    <div class="cell rail hud-rail"><RailSettings :status="RAIL_STATUS" :devices="DEVICES" /></div>
    <div class="cell widget">
      <Companion voice="lux" mode="claude" :feed="WIDGET_FEED" :agents="WIDGET_AGENTS" :max-height="WIDGET_HEIGHT_PX" draggable />
    </div>
    <div class="cell desktop">
      <div class="companion-transparent"><div class="companion-window" :style="{ height: `${SEE_THROUGH_WINDOW_PX}px` }">
        <div class="companion-host"><Companion voice="lux" mode="idle" :feed="WIDGET_FEED" :agents="WIDGET_AGENTS" :max-height="WIDGET_HEIGHT_PX" draggable /></div>
      </div></div>
    </div>
  </div>
</template>

<style scoped>
.preset-row { display:grid; grid-template-columns:220px 500px 268px 270px 330px 330px; gap:20px; align-items:start; padding:22px 24px; border-bottom:1px solid var(--line); }
.about h2 { margin:0; font:600 20px/1.2 var(--sans); letter-spacing:-.3px; color:var(--ink); }
.tone { margin:4px 0 0; font-size:11px; color:var(--muted); }
.idea { margin:10px 0 12px; font-size:12px; line-height:1.5; color:var(--ink); }
.when { margin-left:8px; font:600 10px/1 var(--sans); letter-spacing:.08em; text-transform:uppercase; color:var(--muted); vertical-align:middle; }
.values { margin:8px 0 12px; font:10px/1.4 var(--mono); color:var(--muted); }
/* A before row sits right above its after row: one hairline between them. */
.preset-row.before { border-bottom-style:dashed; }
.chips { display:flex; flex-wrap:wrap; gap:4px 10px; }
.chip { display:inline-flex; align-items:center; gap:5px; font-size:10px; color:var(--muted); }
.chip i { width:14px; height:14px; border-radius:4px; box-shadow:inset 0 0 0 1px color-mix(in srgb, var(--ink) 22%, transparent); }
.meanings { display:flex; align-items:center; gap:5px; margin-top:10px; font-size:10px; color:var(--muted); }
.meanings i { width:10px; height:10px; border-radius:50%; }
.meanings span { margin-left:4px; }
.cell { min-width:0; }
/* The conversation sits on a panel, as in the window. */
.convo { background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:14px; }
.rail { border-left:1px solid var(--line); padding-left:18px; }
/* Half a white desktop, half a black one, under the see-through widget. */
.desktop { padding:12px; border-radius:10px; background:linear-gradient(90deg, #ffffff 0 50%, #000000 50% 100%); }
</style>
