<script setup lang="ts">
/** One scheme on the whole product: the header with the recoloured mark,
 *  the conversation list, the conversation with its rail, and below it a
 *  glimpse of Settings, the marks and the palette. Real components and the
 *  production layout styles; only the tokens around them change. */
import { computed, ref } from "vue";
import AgentTabs from "../../components/AgentTabs.vue";
import AudioControls from "../../components/AudioControls.vue";
import ConversationLog from "../../components/ConversationLog.vue";
import ConversationRail from "../../components/ConversationRail.vue";
import ConversationTelemetry from "../../components/ConversationTelemetry.vue";
import HeaderVoiceControls from "../../components/HeaderVoiceControls.vue";
import HudPanel from "../../components/HudPanel.vue";
import RailSettings from "../../components/RailSettings.vue";
import RealtimeToggle from "../../components/RealtimeToggle.vue";
import SettingsView from "../../components/SettingsView.vue";
import VoicePersona from "../../components/VoicePersona.vue";
import type { DaemonStatus } from "../../types";
import { CHARACTER, DEVICES, FEED, LIST_ARGS, RAIL_STATUS, REALTIME_METER } from "./fixtures";
import SchemeFrame from "./SchemeFrame.vue";
import SchemeMark from "./SchemeMark.vue";
import SchemePalette from "./SchemePalette.vue";
import { SCHEMES, type SchemeId } from "./schemes";

const props = defineProps<{ scheme: SchemeId }>();
const meta = computed(() => SCHEMES.find((s) => s.id === props.scheme)!);

// The window is drawn at a fixed desktop size (and pinned to the desktop
// layout in the styles below): this board compares colour, not layout.
const WINDOW_HEIGHT_PX = 820;
const SETTINGS_HEIGHT_PX = 380;

const viewed = ref(LIST_ARGS.viewed);
const status = ref<DaemonStatus>(RAIL_STATUS);
const persona = ref({ muted: false, character: { ...CHARACTER } });
const live = ref(true);
</script>

<template>
  <SchemeFrame :scheme="scheme" class="board">
    <main class="hud window" :style="{ height: `${WINDOW_HEIGHT_PX}px` }">
      <header class="topbar">
        <div class="topbar-logobox">
          <div class="logo">
            <SchemeMark :colors="meta.mark.app" />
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

    <div class="below">
      <section class="hud settings-glimpse" :style="{ height: `${SETTINGS_HEIGHT_PX}px` }" aria-label="Settings glimpse">
        <HudPanel title="Settings">
          <SettingsView api-key-hint="····kRc9" :devices="DEVICES" selected-device="Jabra Link 380">
            <template #audio-controls><AudioControls :status="status" :devices="DEVICES" /></template>
          </SettingsView>
        </HudPanel>
      </section>
      <aside class="side">
        <div class="marks">
          <figure v-for="kind in (['app', 'dev'] as const)" :key="kind">
            <div class="mark-row">
              <SchemeMark :colors="meta.mark[kind]" :size="96" />
              <SchemeMark :colors="meta.mark[kind]" :size="32" />
              <SchemeMark :colors="meta.mark[kind]" :size="16" />
            </div>
            <figcaption>{{ kind === "app" ? "App icon" : "Dev build" }}</figcaption>
          </figure>
        </div>
        <SchemePalette :scheme="scheme" />
      </aside>
    </div>
  </SchemeFrame>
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
.below { display:grid; grid-template-columns:minmax(0, 1fr) 420px; gap:24px; padding:8px 20px 0; }
.settings-glimpse { padding:0; overflow:hidden; border-radius:var(--radius); }
.side { display:grid; align-content:start; gap:20px; }
.marks { display:flex; gap:28px; }
.marks figure { margin:0; display:grid; gap:6px; }
.mark-row { display:flex; align-items:flex-end; gap:12px; }
figcaption { font-size:11px; color:var(--muted); }
</style>
