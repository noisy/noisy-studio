import type { Ref } from "vue";
import { cancelTranscript, interruptPlayback, speakText, togglePlaybackPause } from "../api/client";
import { replaySpeechText } from "../components/bubbleStatus";
import { statusToState } from "../machines/chat";
import type { Utterance } from "../types";
import type { Intents } from "./useIntents";

export function usePlayback(intents: Intents, viewedAgent: Ref<string | null>) {
  function skipPlayback() {
    const id = intents.replica.value?.playing_utterance_id;
    return intents.run({
      key: "interrupt", label: "Stop playback", policy: "refuse", send: interruptPlayback,
      confirms: s => !id || s.playing_utterance_id !== id,
    });
  }

  function replay(utterance: Utterance) {
    if (intents.replica.value?.playing_utterance_id === utterance.id) return skipPlayback();
    const agent = viewedAgent.value ?? undefined;
    return intents.run({
      key: `replay:${utterance.id}`, label: "Replay", policy: "refuse",
      send: () => speakText(replaySpeechText(utterance.text), utterance.id, agent),
    });
  }

  function pausePlayback() {
    const id = intents.replica.value?.playing_utterance_id;
    const paused = !intents.replica.value?.playback_paused;
    return intents.run({
      key: "pause", label: paused ? "Pause playback" : "Resume playback", policy: "refuse",
      preview: s => s.playing_utterance_id === id ? { playback_paused: paused } : {},
      send: async () => {
        if ((await togglePlaybackPause()).paused !== paused) throw new Error("Playback changed. Check the current clip.");
      },
      confirms: s => s.playing_utterance_id !== id || s.playback_paused === paused,
    });
  }

  function cancel({ id }: Utterance) {
    return intents.run({
      key: `cancel:${id}`, label: "Recall transcript", policy: "refuse", send: () => cancelTranscript(id),
      confirms: (_, all) => {
        const card = all.find(u => u.id === id);
        return !card || statusToState("user", card) === "cancelled";
      },
    });
  }

  return { replay, pausePlayback, cancel, skipPlayback };
}
