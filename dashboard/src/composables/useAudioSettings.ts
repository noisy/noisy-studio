import type { Intents } from "./useIntents";
import { readonly, ref, type Ref } from "vue";
import { setMuted, setVoiceMuted, setAgentMuted, setListeningMode, setMode, setSettings } from "../api/client";
import { audioControls, type AudioChange, type AudioControlId } from "../components/audioControls";
import type { DaemonStatus, ListeningMode, SettingsPatch } from "../types";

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

type Controls = Pick<Intents, "run" | "status">;

export function preference(intents: Pick<Intents, "run">, label: string, patch: Partial<DaemonStatus>, send: () => Promise<unknown>,
  { preview = true } = {}) {
  const field = Object.keys(patch)[0] as keyof DaemonStatus;
  return intents.run({
    key: field, label, policy: "queue", kind: "preference_error", send,
    preview: preview ? () => patch : undefined,
    confirms: s => s[field] === patch[field],
    failure: () => "Could not confirm the preference change. Check the current value and retry.",
  });
}

export function useAudioSettings(cuesEnabled: Ref<boolean>, intents: Controls) {
  // The mic mute is never previewed: a red MUTED while the daemon may still
  // hear you would be a privacy lie. The mic button shows the requested state
  // as pending ("Muting…") until a snapshot confirms it. A click while it is
  // pending asks for the opposite, so it undoes the first one.
  const micPending = ref<boolean | null>(null);
  let micClicks = 0;
  function changeAudio({ id, value }: AudioChange) {
    if (id === "cues") {
      cuesEnabled.value = value === "on";
      return;
    }
    if (id === "recognition") {
      const mode = value as "batch" | "live";
      return preference(intents, "Recognition", { mode, recognition_mode: mode }, () => setMode(mode));
    }
    const patch = patches[id](value);
    const { hotkeys, ...fields } = patch;
    const label = audioControls(intents.status.value, [], cuesEnabled.value).find(control => control.id === id)!.label;
    const preview = fields.tts_mode ? { ...fields, speech_output_mode: fields.tts_mode } : fields;
    return preference(intents, label, preview, () => setSettings(patch));
  }

  function setHotkey(action: string, chord: string) {
    let problem = "";
    return intents.run({
      key: `hotkey:${action}`, label: "Keyboard shortcut", policy: "queue", kind: "preference_error",
      preview: ({ hotkeys }) => hotkeys ? { hotkeys: { ...hotkeys,
        stored: { ...hotkeys.stored, [action]: chord }, bindings: { ...hotkeys.bindings, [action]: chord },
      } } : {},
      send: async () => {
        const result = await setSettings({ hotkeys: { [action]: chord } });
        const issue = result.hotkey_problems?.[action];
        if (issue && issue.kind !== "system") {
          problem = issue.detail;
          throw new Error(problem);
        }
      },
      confirms: s => (s.hotkeys?.stored?.[action] ?? "") === chord,
      failure: () => problem || "Could not save shortcut. Check the current binding and retry.",
    });
  }

  function toggleAgentMute(agent: string | null) {
    if (!agent) return;
    const muted = !intents.status.value?.muted_agents?.includes(agent);
    return intents.run({
      key: `mute:${agent}`, label: "Conversation mute", policy: "queue",
      send: () => setAgentMuted(agent, muted),
      preview: ({ muted_agents = [] }) => ({
        muted_agents: [...muted_agents.filter(name => name !== agent), ...(muted ? [agent] : [])],
      }),
      confirms: s => !!s.muted_agents?.includes(agent) === muted,
    });
  }

  return {
    changeAudio, setHotkey, toggleAgentMute,
    micPending: readonly(micPending),
    toggleMute() {
      const muted = !(micPending.value ?? intents.status.value?.muted);
      const click = ++micClicks;
      micPending.value = muted;
      return preference(intents, "Microphone mute", { muted }, () => setMuted(muted), { preview: false })
        .finally(() => { if (click === micClicks) micPending.value = null; });
    },
    toggleVoiceMute() {
      const voice_muted = !intents.status.value?.voice_muted;
      return preference(intents, "Agent audio", { voice_muted }, () => setVoiceMuted(voice_muted));
    },
    pickMic: (value: string) => changeAudio({ id: "microphone", value }),
    pickListeningMode: (mode: ListeningMode) => preference(intents, "Listening mode", { listening_mode: mode }, () => setListeningMode(mode)),
  };
}
