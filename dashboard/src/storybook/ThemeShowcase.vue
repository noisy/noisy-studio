<script setup lang="ts">
/** One built-in theme on the whole product: the header, the conversation
 *  list, the conversation with its text box and its rail, and below it the palette. Real components and the production layout styles,
 *  inside a ThemeScope - exactly how the app wears a theme on <html>.
 *  `open` opens one of the rail's popovers, for overlay checks, or the
 *  text box under the conversation (closed, it is the "T" icon). */
import { nextTick, onMounted, ref } from "vue";
import AgentTabs from "../components/AgentTabs.vue";
import ConversationLog from "../components/ConversationLog.vue";
import ConversationRail from "../components/ConversationRail.vue";
import ConversationTelemetry from "../components/ConversationTelemetry.vue";
import HeaderVoiceControls from "../components/HeaderVoiceControls.vue";
import HudPanel from "../components/HudPanel.vue";
import RailSettings from "../components/RailSettings.vue";
import RealtimeToggle from "../components/RealtimeToggle.vue";
import TextComposer from "../components/TextComposer.vue";
import ThemeScope from "../components/ThemeScope.vue";
import VoicePersona from "../components/VoicePersona.vue";
import { useTextComposer } from "../composables/useTextComposer";
import type { BaseId } from "../theme/bases";
import type { DaemonStatus } from "../types";
import ThemePalette from "./ThemePalette.vue";
import { CHARACTER, DEVICES, FEED, LIST_ARGS, RAIL_STATUS, REALTIME_METER } from "./themeShowcase.fixture";

const props = withDefaults(defineProps<{ theme: BaseId; open?: "voices" | "character" | "text" | null }>(), { open: null });

// A fixed desktop size, pinned to the desktop layout in the styles below:
// this board compares colour, not layout.
const WINDOW_HEIGHT_PX = 820;

const viewed = ref(LIST_ARGS.viewed);
const status = ref<DaemonStatus>(RAIL_STATUS);
const persona = ref({ muted: false, character: { ...CHARACTER } });
const live = ref(true);
const root = ref<HTMLElement | null>(null);

// The text box's open state is remembered per conversation: set it on every
// mount, so a board never inherits another story's.
const COMPOSER_AGENT = "theme-showcase";
const composer = useTextComposer();
composer.setOpen(COMPOSER_AGENT, props.open === "text");
composer.drafts[COMPOSER_AGENT] = props.open === "text" ? "Quietly, I'm in a meeting:\nis the release build green?" : "";

onMounted(async () => {
  await nextTick();
  const trigger = props.open === "voices" ? ".voicecur" : props.open === "character" ? ".character-button" : null;
  if (trigger) root.value?.querySelector<HTMLButtonElement>(trigger)?.click();
});
</script>

<template>
  <ThemeScope :theme="theme" class="board">
    <div ref="root">
      <main class="hud window" :style="{ height: `${WINDOW_HEIGHT_PX}px` }">
        <header class="topbar">
          <div class="topbar-logobox">
            <div class="logo">
              <svg width="46" height="46" viewBox="0 0 46 46" aria-hidden="true">
                <rect x="4" y="4" width="38" height="38" rx="11" fill="var(--surface-hover)" />
                <g stroke="currentColor" stroke-width="2" stroke-linecap="round">
                  <line x1="17" y1="20" x2="17" y2="26" /><line x1="21" y1="16" x2="21" y2="30" />
                  <line x1="25" y1="19" x2="25" y2="27" /><line x1="29" y1="21" x2="29" y2="25" />
                </g>
              </svg>
              <div><div class="title">Noisy Studio</div><div class="sub">Your voice, in the workflow</div></div>
            </div>
          </div>
          <div class="sysstate">
            <HeaderVoiceControls :status="status" :offline="false" :level="0.42" />
            <button class="ctl header-action">Settings</button>
          </div>
        </header>
        <div class="cols" style="--left-column-width:268px">
          <div class="col-left">
            <AgentTabs class="convo-list" v-bind="LIST_ARGS" :viewed="viewed" @select="viewed = $event" />
          </div>
          <div class="col-mid">
            <HudPanel class="convo-panel" aria-label="noisy-studio · dashboard">
              <div class="convo-body">
                <div class="convo-main">
                  <ConversationLog :utterances="FEED" :playing-id="4" />
                  <TextComposer :agent="COMPOSER_AGENT" />
                  <ConversationTelemetry :stt-latency-ms="820" :tts-latency-ms="1430" :user-cost-usd="0.0011" :claude-cost-usd="0.0073" :stt-seconds="10.7" :tts-chars="214" />
                </div>
                <ConversationRail>
                  <section class="railbox">
                    <VoicePersona voice="lux" :speaking="true" :muted="persona.muted" :character="persona.character"
                      @toggle-mute="persona.muted = !persona.muted" @character-change="Object.assign(persona.character, $event)" />
                  </section>
                  <section class="railbox">
                    <RealtimeToggle :here="live" :meter="live ? REALTIME_METER : null" :disabled="false" @start="live = true" @stop="live = false" />
                  </section>
                  <RailSettings :status="status" :devices="DEVICES" />
                </ConversationRail>
              </div>
            </HudPanel>
          </div>
        </div>
      </main>
      <aside class="below">
        <ThemePalette :theme="theme" />
      </aside>
    </div>
  </ThemeScope>
</template>

<style scoped>
.board { width:1440px; padding-bottom:20px; }
.window { min-height:0; }
/* The window keeps the desktop layout whatever the canvas: dashboard.css
   stacks the rail under a viewport 700 px tall or 900 px wide, and a
   Storybook canvas with the addons panel open is often shorter. These
   restate the desktop rules one class stronger. */
.window .cols { display:grid; grid-template-columns:var(--left-column-width, 268px) minmax(0, 1fr); gap:20px; flex:1; }
.window .col-left { overflow-y:auto; }
.window .convo-body { flex-direction:row; overflow:visible; }
.window .convo-main { flex:1; min-height:0; }
.window :deep(.rail-shell) { width:var(--rail-width, 260px); max-width:max(var(--rail-min, 180px), calc(100% - var(--log-min, 384px))); }
.window :deep(.convo-rail) { overflow-y:auto; border-top:0; border-left:1px solid var(--line); padding:0 0 0 20px; }
.below { padding:8px 20px 0; }
</style>
