<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { VOICES } from "./characterMath";
import { useFavouriteVoices } from "../composables/useFavouriteVoices";
import VoiceAvatar from "./VoiceAvatar.vue";

// The voice picker: a collapsed current pick that unfolds into a
// scrollable list (portrait thumb left, name right). Emits the new voice
// name; persisting it is the parent's business.
const props = withDefaults(defineProps<{ voice: string; voiceLabels?: Record<string, string>; open?: boolean }>(), { open: undefined });
const emit = defineEmits<{ change: [voice: string]; "update:open": [open: boolean] }>();

const THUMB_PX = 44;
const ROW_PX = THUMB_PX + 8;
const availableHeight = ref(364);
const listStyle = computed(() => ({
  "--thumb": `${THUMB_PX}px`, "--row": `${ROW_PX}px`,
  maxHeight: `${availableHeight.value}px`,
}));
const root = ref<HTMLElement | null>(null);
function measureAvailableHeight() {
  const button = trigger.value;
  if (button) {
    const rail = button.closest('.convo-rail');
    const bottom = Math.min(window.innerHeight, rail?.getBoundingClientRect().bottom ?? window.innerHeight);
    availableHeight.value = Math.max(ROW_PX, bottom - button.getBoundingClientRect().bottom - 8);
  }
}
// Favourites come first, in the list's own order. The order is taken when the
// list opens: starring a voice must not move the row from under the pointer.
const { favourites, isFavourite, toggleFavourite } = useFavouriteVoices();
const starredAtOpen = ref<string[]>([]);
const voices = computed(() => {
  const names = Object.keys(VOICES) as (keyof typeof VOICES)[];
  const first = names.filter((name) => starredAtOpen.value.includes(name));
  return [...first, ...names.filter((name) => !first.includes(name))]
    .map((name, index) => ({ name, gender: VOICES[name], lastFavourite: index === first.length - 1 }));
});
const labelOf = (name: string) => props.voiceLabels?.[name] ?? name;

async function toggle() {
  if (open.value) { close(); return; }
  measureAvailableHeight();
  open.value = true;
  await nextTick();
  const selected = root.value?.querySelector<HTMLButtonElement>('.row.sel');
  selected?.focus({ preventScroll: true });
  selected?.scrollIntoView?.({ block: 'nearest' });
}
function dismissOutside(event: PointerEvent) {
  if (open.value && event.target instanceof Node && !root.value?.contains(event.target)) open.value = false;
}
function updateOnResize() { if (open.value) measureAvailableHeight(); }
onMounted(() => {
  document.addEventListener('pointerdown', dismissOutside);
  window.addEventListener('resize', updateOnResize);
});
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', dismissOutside);
  window.removeEventListener('resize', updateOnResize);
});

const internalOpen = ref(false);
const open = computed({
  get: () => props.open ?? internalOpen.value,
  set: (value: boolean) => {
    if (value) starredAtOpen.value = [...favourites.value];
    internalOpen.value = value;
    emit("update:open", value);
  },
});
const trigger = ref<HTMLButtonElement | null>(null);
function close() {
  open.value = false;
  trigger.value?.focus();
}
const currentLabel = computed(() => props.voiceLabels?.[props.voice] ?? props.voice);
function pick(name: string) {
  close();
  if (name !== props.voice) emit("change", name);
}
</script>

<template>
  <div ref="root" class="voiceselector">
    <button ref="trigger" class="voicecur" type="button" :aria-expanded="open" aria-label="Choose voice" :title="`Voice: ${currentLabel}`" @click="toggle" @keydown.escape="close">
      <span class="lbl">VOICE</span>
      <svg width="14" height="14" viewBox="0 0 14 14">
        <circle cx="7" cy="7" r="5.5" fill="none" stroke="var(--violet)" stroke-width="1" />
        <circle cx="7" cy="7" r="2" fill="var(--violet)" />
      </svg>
      <span class="vname">{{ currentLabel.toUpperCase() || "—" }}</span>
      <span class="arrow">{{ open ? "▴" : "▾" }}</span>
    </button>
    <div v-if="open" class="voicelist" :style="listStyle">
      <div v-for="{ name, gender, lastFavourite } in voices" :key="name" class="option" :class="{ 'last-favourite': lastFavourite }" @keydown.escape.stop="close">
        <button type="button" class="row" :aria-pressed="name === voice" :class="{ sel: name === voice }" :title="gender" @click="pick(name)">
          <VoiceAvatar class="thumb" :voice="name" :size="THUMB_PX" />
          <span class="name">{{ labelOf(name).toUpperCase() }}</span>
        </button>
        <button
          type="button" class="star" :class="{ on: isFavourite(name) }" :aria-pressed="isFavourite(name)" :aria-label="`Favourite: ${labelOf(name)}`"
          :title="isFavourite(name) ? 'Remove from favourites' : 'Favourite: first in this list from the next time you open it'" @click="toggleFavourite(name)"
        >
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 1.6 9.9 5.6 14.3 6.1 11 9.1 11.9 13.5 8 11.3 4.1 13.5 5 9.1 1.7 6.1 6.1 5.6Z" /></svg>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.voiceselector { position: relative; }
.voicecur {
  width:100%;
  display: flex; align-items: center; gap: 10px;
  border: 1px solid var(--line-strong); padding: 7px 12px;
  background: color-mix(in srgb, var(--violet) 6%, transparent); cursor: pointer;
  border-radius: 8px;
}
.voicecur .lbl { flex: none; font-size: 11px; letter-spacing: normal; color: var(--muted); }
.voicecur svg { flex: none; }
/* A long engine label ("macOS system voice") ends in an ellipsis; the button title keeps it whole. */
.voicecur .vname { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; letter-spacing: normal; color: var(--cyan-hi); text-shadow: none; }
.voicecur .arrow { flex: none; margin-left: auto; color: var(--cyan-dim); font-size: 11px; }
.voicelist {
  position: absolute;
  top:calc(100% + 6px);
  left: 0;
  right: 0;
  z-index: 20;
  overflow-y: auto;
  scrollbar-width: thin;
  scrollbar-color: var(--line-strong) transparent;
  background: var(--panel-solid, #071626);
  border: 1px solid var(--line-strong);
  box-shadow: 0 12px 28px #0006;
  border-radius: 8px;
}
.row {
  width:100%; border:0; color:var(--ink); background:transparent; text-align:left; border-radius:0;
  display: flex;
  align-items: center;
  gap: 12px;
  height: var(--row);
  box-sizing: border-box;
  padding: 4px 44px 4px 4px; /* the star's slot */
  cursor: pointer;
}
.row:focus-visible, .star:focus-visible { outline-offset: -2px; } /* whole inside the scrolling list */
.option { position: relative; border-bottom: 1px solid color-mix(in srgb, var(--violet) 8%, transparent); }
.option:last-child { border-bottom: none; }
.option.last-favourite { border-bottom: 2px solid var(--line-strong); }
/* Taste, not a status: the neutral, never amber (waiting). */
.star {
  position: absolute; top: 50%; right: 6px; width: 32px; height: 32px; padding: 8px; transform: translateY(-50%);
  border: 0; border-radius: 8px; background: transparent; cursor: pointer;
}
.star svg { display: block; width: 16px; height: 16px; fill: none; stroke: var(--muted); stroke-width: 1.2; stroke-linejoin: round; }
.star:hover svg { stroke: var(--cyan-hi); }
.star.on svg { fill: var(--cyan-hi); stroke: var(--cyan-hi); }
.row:hover { background: color-mix(in srgb, var(--violet) 8%, transparent); }
.row.sel { background: color-mix(in srgb, var(--violet) 14%, transparent); }
.row.sel .name { color: var(--cyan-hi); text-shadow: none; }
.thumb {
  width: var(--thumb);
  height: var(--thumb);
  box-sizing: border-box;
  flex: none;
  border: 1px solid var(--line);
  border-radius: 8px;
}
.thumb.blank {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 18px;
  font-weight: 700;
  color: var(--cyan-dim);
}
.name { font-size: 15px; letter-spacing: normal; color: var(--muted); }
.row:hover .name { color: var(--cyan); }
</style>
