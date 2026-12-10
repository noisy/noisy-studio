import { ref, watch } from "vue";
import { AUDIO_CONTROL_IDS, type AudioControlId } from "../components/audioControls";

/** The audio controls the rail's Settings shows, chosen per browser; every
 * control also stays in Settings › Audio. */
export const DEFAULT_RAIL_CONTROLS: readonly AudioControlId[] = ["turn", "silence", "microphone"];
const STORAGE_KEY = "noisy.layout.railControls";

function storedChoice(): AudioControlId[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "null");
    if (Array.isArray(saved)) return AUDIO_CONTROL_IDS.filter((id) => saved.includes(id));
  } catch { /* the default when storage is unavailable or damaged */ }
  return [...DEFAULT_RAIL_CONTROLS];
}

export function useRailControls() {
  const chosen = ref<AudioControlId[]>(storedChoice());
  watch(chosen, (value) => {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(value)); } catch { /* session only */ }
  });
  function toggle(id: AudioControlId) {
    chosen.value = chosen.value.includes(id) ? chosen.value.filter((c) => c !== id) : [...chosen.value, id];
  }
  return { chosen, toggle };
}
