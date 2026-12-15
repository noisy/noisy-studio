import type { Ref } from "vue";
import { setListeningMode, setMode, setSettings } from "../api/client";
import type { AudioChange, AudioControlId } from "../components/audioControls";
import type { ListeningMode, SettingsPatch } from "../types";

type PatchControl = Exclude<AudioControlId, "cues" | "recognition">;
const patches: Record<PatchControl, (value: string) => SettingsPatch> = {
  microphone: input_device => ({ input_device }),
  language: language => ({ language }),
  turn: value => ({ detection_mode: value as SettingsPatch["detection_mode"] }),
  agent: value => ({ tts_mode: value as SettingsPatch["tts_mode"] }),
  speed: value => ({ default_speed: Number(value) }),
  length: value => ({ max_utterance_ms: Number(value) }),
  silence: value => ({ end_silence_ms: Number(value) }),
  liveSilence: value => ({ realtime_end_silence_ms: Number(value) }),
  sensitivity: value => ({ mic_sensitivity: Number(value) }),
  smart: value => ({ smart_turn: Number(value) }),
  liveIdle: value => ({ realtime_idle_minutes: Number(value) }),
  liveDelivery: value => ({ realtime_delivery: value as SettingsPatch["realtime_delivery"] }),
};

export function useAudioSettings(cuesEnabled: Ref<boolean>, reportError: (kind: string, detail: string) => void) {
  async function save(request: Promise<void>) {
    try {
      await request;
    } catch (error) {
      // Only a storage failure has a matching diagnostic from the daemon.
      const storage = error instanceof Error && "status" in error && error.status === 503;
      reportError(storage ? "settings_error" : "preference_error", "Could not confirm the preference change. Check the current value and retry.");
    }
  }

  function changeAudio({ id, value }: AudioChange) {
    if (id === "cues") {
      cuesEnabled.value = value === "on";
      return;
    }
    if (id === "recognition") return save(setMode(value as "batch" | "live"));
    return save(setSettings(patches[id](value)));
  }

  return {
    changeAudio,
    pickMic: (value: string) => changeAudio({ id: "microphone", value }),
    pickListeningMode: (mode: ListeningMode) => save(setListeningMode(mode)),
    setHotkey: (action: string, chord: string) => save(setSettings({ hotkeys: { [action]: chord } })),
  };
}
