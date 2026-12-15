import { createIntents } from "./useIntents";
import { computed, ref, shallowRef } from "vue";
import { beforeEach, expect, it, vi } from "vitest";
import { setListeningMode, setMode, setMuted, setSettings } from "../api/client";
import type { DaemonStatus } from "../types";
import { useAudioSettings } from "./useAudioSettings";

vi.mock("../api/client", () => ({
  setSettings: vi.fn(async () => ({})), setMode: vi.fn(async () => {}), setListeningMode: vi.fn(async () => {}),
  setMuted: vi.fn(async () => {}),
}));
beforeEach(() => vi.clearAllMocks());
const route = { status: computed(() => null), run: async ({send}: {send: (check: () => void) => Promise<unknown>}) => { await send(vi.fn()); return true; } };
const commands = (report: ReturnType<typeof vi.fn>) => createIntents(ref(null), ref(false), report, vi.fn());

it.each([
  ["microphone", "Mic 1", { input_device: "Mic 1" }],
  ["language", "pl", { language: "pl" }],
  ["turn", "ptt", { detection_mode: "ptt" }],
  ["agent", "batch", { tts_mode: "batch" }],
  ["speed", "1.25", { default_speed: 1.25 }],
  ["length", "60000", { max_utterance_ms: 60000 }],
  ["silence", "1200", { end_silence_ms: 1200 }],
  ["liveSilence", "0", { realtime_end_silence_ms: 0 }],
  ["sensitivity", "65", { mic_sensitivity: 65 }],
  ["smart", "0.7", { smart_turn: 0.7 }],
  ["liveIdle", "10", { realtime_idle_minutes: 10 }],
  ["liveDelivery", "pauses", { realtime_delivery: "pauses" }],
] as const)("maps %s to its typed setting", async (id, value, patch) => {
  await useAudioSettings(ref(false), route).changeAudio({ id, value });
  expect(vi.mocked(setSettings).mock.calls).toEqual([[patch]]);
});

it("routes recognition and local cues outside the settings patch", async () => {
  const cues = ref(false);
  const { changeAudio } = useAudioSettings(cues, route);
  await changeAudio({ id: "recognition", value: "live" });
  await changeAudio({ id: "cues", value: "on" });
  expect(setSettings).not.toHaveBeenCalled();
  expect(setMode).toHaveBeenCalledWith("live");
  expect(cues.value).toBe(true);
});

it("reports failed preferences, modes and shortcuts without exposing error details", async () => {
  const report = vi.fn();
  const audio = useAudioSettings(ref(false), commands(report));
  const error = new Error("private-path");
  vi.mocked(setSettings).mockRejectedValueOnce(error).mockRejectedValueOnce(error);
  vi.mocked(setListeningMode).mockRejectedValueOnce(error);
  vi.mocked(setMode).mockRejectedValueOnce(error);
  await audio.pickMic("Mic 1");
  await audio.setHotkey("hold", "F8");
  await audio.pickListeningMode("focus");
  await audio.changeAudio({ id: "recognition", value: "batch" });
  expect(report).toHaveBeenCalledTimes(4);
  expect(report).toHaveBeenCalledWith("preference_error", expect.stringContaining("retry"));
  expect(JSON.stringify(report.mock.calls)).not.toContain(error.message);
});

// Only a storage failure (503) has a matching daemon diagnostic to pair with.
it.each([
  ["HTTP 400", Object.assign(new Error(), { status: 400 }), "preference_error"],
  ["HTTP 500", Object.assign(new Error(), { status: 500 }), "preference_error"],
  ["a network rejection", new TypeError("Failed to fetch"), "preference_error"],
  ["HTTP 503", Object.assign(new Error(), { status: 503 }), "settings_error"],
] as const)("classifies %s", async (_, error, kind) => {
  const report = vi.fn();
  vi.mocked(setSettings).mockRejectedValueOnce(error);
  await useAudioSettings(ref(false), commands(report)).pickMic("Mic 1");
  expect(report.mock.calls).toEqual([[kind, expect.any(String)]]);
});

it("never previews a mic mute: it stays pending until the daemon confirms, and queues offline", async () => {
  const offline = ref(true);
  const replica = shallowRef({ muted: false } as DaemonStatus);
  const intents = createIntents(replica, offline, vi.fn(), vi.fn());
  const audio = useAudioSettings(ref(false), intents);
  void audio.toggleMute();
  const queued = [intents.status.value?.muted, audio.micPending.value, vi.mocked(setMuted).mock.calls.length];
  offline.value = false;
  intents.applied();
  await Promise.resolve();
  replica.value = { muted: true } as DaemonStatus;
  intents.applied();
  await vi.waitFor(() => expect(audio.micPending.value).toBe(null));

  expect([queued, vi.mocked(setMuted).mock.calls]).toEqual([[false, true, 0], [[true]]]);
});

it("undoes a pending mic mute with a second click", async () => {
  const intents = createIntents(shallowRef({ muted: false } as DaemonStatus), ref(true), vi.fn(), vi.fn());
  const audio = useAudioSettings(ref(false), intents);
  void audio.toggleMute();
  void audio.toggleMute();
  expect(audio.micPending.value).toBe(false);
});

it("surfaces a shortcut collision even when the daemon returns HTTP success", async () => {
  const report = vi.fn();
  vi.mocked(setSettings).mockResolvedValueOnce({ hotkey_problems: { hold: { kind: "collision", detail: "Already assigned" } } });
  await useAudioSettings(ref(false), commands(report)).setHotkey("hold", "F8");
  expect(report).toHaveBeenCalledWith("preference_error", expect.stringContaining("Already assigned"));
});
