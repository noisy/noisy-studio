<script setup lang="ts">
import { ref, nextTick, onMounted, onBeforeUnmount } from "vue";
import CharacterReadout from "./CharacterReadout.vue";
import type { Character } from "../types";
import VoiceSelector from "./VoiceSelector.vue";
import VoiceAvatar from "./VoiceAvatar.vue";

// Voice identity, quick mute, and the voice picker for the viewed session.
// Two layouts by the component's own width (container query below):
//   - narrow: a smaller portrait beside stacked Mute / Character, the voice
//     picker under both;
//   - wide: the full portrait beside Mute | Character in one row, the voice
//     picker under them, bottom-aligned with the portrait - no dead space.
// Both popups open under the whole block at its full width.
const props = defineProps<{
  voice: string;
  character?: Character | null;
  voiceLabels?: Record<string, string>;
  speaking?: boolean;
  muted?: boolean;
  pending?: boolean;
  error?: string;
}>();

defineEmits<{ change: [voice: string]; "toggle-mute": []; characterChange: [patch: Partial<Character>] }>();

// Geometry. The narrow portrait is the full one zoomed (resizing the img would
// crop the avatar's sprite sheet). The wide layout starts at 300 px of the
// block's own width - a literal in the container query below, because CSS
// cannot read a variable there.
const PORTRAIT_PX = 96;
const NARROW_PORTRAIT_PX = 64;
const POPOVER_GAP_PX = 6;
const RAIL_MARGIN_PX = 8;
const geometry = {
  "--portrait": `${PORTRAIT_PX}px`,
  "--narrow-portrait": `${NARROW_PORTRAIT_PX}px`,
  "--narrow-zoom": String(NARROW_PORTRAIT_PX / PORTRAIT_PX),
  "--popover-gap": `${POPOVER_GAP_PX}px`,
};

const popup = ref<"voice" | "character" | null>(null);
const frame = ref<HTMLElement | null>(null);
const characterTrigger = ref<HTMLButtonElement | null>(null);
const characterPanel = ref<HTMLElement | null>(null);
const availableHeight = ref(360);
function measure() {
  const block = frame.value;
  if (!block) return;
  const bottom = Math.min(window.innerHeight, block.closest(".convo-rail")?.getBoundingClientRect().bottom ?? window.innerHeight);
  availableHeight.value = Math.max(80, bottom - block.getBoundingClientRect().bottom - POPOVER_GAP_PX - RAIL_MARGIN_PX);
}
async function toggleCharacter() {
  popup.value = popup.value === "character" ? null : "character";
  if (popup.value !== "character") return;
  measure();
  await nextTick();
  characterPanel.value?.querySelector<HTMLElement>("input, button")?.focus({ preventScroll: true });
}
function dismiss(event: Event) {
  if (popup.value !== "character" || !(event.target instanceof Node)) return;
  if (characterPanel.value?.contains(event.target) || characterTrigger.value?.contains(event.target)) return;
  popup.value = null;
}
function escape(event: KeyboardEvent) {
  if (event.key === "Escape" && popup.value === "character") {
    popup.value = null;
    characterTrigger.value?.focus({ preventScroll: true });
  }
}
onMounted(() => {
  document.addEventListener("pointerdown", dismiss);
  document.addEventListener("focusin", dismiss);
  document.addEventListener("keydown", escape);
  window.addEventListener("resize", measure);
});
onBeforeUnmount(() => {
  document.removeEventListener("pointerdown", dismiss);
  document.removeEventListener("focusin", dismiss);
  document.removeEventListener("keydown", escape);
  window.removeEventListener("resize", measure);
});
</script>

<template>
  <div class="persona" :class="{ speaking, muted }" :style="geometry">
    <div ref="frame" class="frame">
      <div class="portrait-slot">
        <button class="portrait"
          :aria-label="muted ? 'Unmute this conversation' : 'Mute this conversation'"
          :aria-pressed="!!muted" @click="$emit('toggle-mute')">
          <VoiceAvatar :voice="voice" :size="PORTRAIT_PX" />
        </button>
        <span v-if="speaking && !muted" class="onair">Speaking</span>
      </div>
      <div class="identity-actions">
        <button
          class="mutebtn" :aria-pressed="!!muted"
          :class="{ on: muted }"
          :title="muted ? 'Unmute this conversation' : 'Mute this conversation'"
          @click.stop="$emit('toggle-mute')"
        >{{ muted ? "Unmute" : "Mute" }}</button>
        <button v-if="character" ref="characterTrigger" class="character-button" :aria-expanded="popup === 'character'" aria-haspopup="dialog" @click="toggleCharacter">Character</button>
      </div>
      <VoiceSelector :open="popup === 'voice'" @update:open="popup = $event ? 'voice' : popup === 'voice' ? null : popup" :voice="voice" :voice-labels="voiceLabels" @change="(v) => $emit('change', v)" />
      <div v-if="popup === 'character' && character" ref="characterPanel" class="character-popover" role="dialog" aria-label="Character settings" :style="{ maxHeight: availableHeight + 'px' }">
        <CharacterReadout :character="character" @change="$emit('characterChange', $event)" />
      </div>
    </div>
    <p v-if="pending" class="save-feedback" role="status">Saving…</p>
    <p v-else-if="error" class="save-feedback" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.save-feedback { margin:0; font:12px var(--sans); color:var(--ink); }
/* z-index: its popups (voice list, Character) must cover the blocks below. A
   size container is its own stacking context in Electron's Chromium (128, not
   in newer ones), so without it the Settings block painted over the open list
   (2026-12-11). */
.persona { position:relative; z-index:3; display:flex; flex-direction:column; gap:12px; container:persona / inline-size; }

/* Narrow (the default): portrait beside stacked actions, voice picker below. */
.frame {
  position:relative; max-width:440px;
  display:grid; grid-template-columns:var(--narrow-portrait) minmax(0,1fr);
  grid-template-areas:"portrait actions" "voice voice"; gap:8px;
}
.portrait-slot { grid-area:portrait; position:relative; align-self:start; }
.portrait { display:flex; padding:0; border:0; background:none; border-radius:18px; zoom:var(--narrow-zoom); }
.muted .portrait { filter:grayscale(.7); }
.onair { position:absolute; left:0; bottom:-5px; font:10px var(--sans); padding:2px 5px; background:var(--panel-solid); color:var(--green); border:1px solid var(--line); border-radius:4px; }
.identity-actions { grid-area:actions; display:flex; flex-direction:column; gap:4px; min-width:0; }
.mutebtn, .character-button {
  flex:1; min-width:0; min-height:28px; padding:4px 8px;
  overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
  font:12px var(--sans); color:var(--ink); background:var(--bg1); border:1px solid var(--line); border-radius:7px; cursor:pointer;
}
.mutebtn:hover { border-color:var(--line-strong); }
.mutebtn.on { color:var(--red); border-color:var(--red); }
.character-button:hover, .character-button[aria-expanded="true"] { border-color:var(--brand-accent); }
/* Static, so the voice list anchors to the frame: full width, under the block. */
.frame > .voiceselector { grid-area:voice; position:static; }
.character-popover { position:absolute; top:calc(100% + var(--popover-gap)); left:0; right:0; z-index:25; box-sizing:border-box; overflow-y:auto; overscroll-behavior:contain; scrollbar-width:thin; padding:12px; border:1px solid var(--line-strong); border-radius:8px; background:var(--panel-solid, #071626); box-shadow:0 12px 28px #0006; }
button:focus-visible { outline:2px solid var(--brand-accent); outline-offset:2px; }

/* Wide, from 300 px of the block's own width (rail 321 px): the full portrait;
   Mute | Character fill the height the voice picker leaves beside it. */
@container persona (min-width: 300px) {
  .frame {
    grid-template-columns:var(--portrait) minmax(0,1fr); grid-template-rows:1fr auto;
    grid-template-areas:"portrait actions" "portrait voice"; column-gap:12px;
  }
  .portrait { zoom:1; }
  .identity-actions { flex-direction:row; gap:6px; }
}
</style>
