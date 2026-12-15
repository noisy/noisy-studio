import { ref } from "vue";
import { beforeEach, expect, it, vi } from "vitest";
import { setListeningMode, setMode, setSettings } from "../api/client";
import { useAudioSettings } from "./useAudioSettings";

vi.mock("../api/client", () => ({
  setSettings: vi.fn(async () => {}), setMode: vi.fn(async () => {}), setListeningMode: vi.fn(async () => {}),
}));
beforeEach(() => vi.clearAllMocks());

it("preserves zero live silence and distinguishes playback speed from recognition mode", async () => {
  const cues = ref(false);
  const { changeAudio } = useAudioSettings(cues, vi.fn());
  await changeAudio({ id: "liveSilence", value: "0" });
  await changeAudio({ id: "speed", value: "1.25" });
  await changeAudio({ id: "recognition", value: "live" });
  await changeAudio({ id: "cues", value: "on" });
  expect(vi.mocked(setSettings).mock.calls).toEqual([[{ realtime_end_silence_ms: 0 }], [{ default_speed: 1.25 }]]);
  expect(setMode).toHaveBeenCalledWith("live");
  expect(cues.value).toBe(true);
});

it("reports failed preferences, modes and shortcuts without exposing error details", async () => {
  const report = vi.fn();
  const audio = useAudioSettings(ref(false), report);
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

it.each([[400, "preference_error"], [503, "settings_error"]] as const)("classifies HTTP %s failures", async (status, kind) => {
  const report = vi.fn();
  vi.mocked(setSettings).mockRejectedValueOnce(Object.assign(new Error(), { status }));
  await useAudioSettings(ref(false), report).pickMic("Mic 1");
  expect(report).toHaveBeenCalledWith(kind, expect.any(String));
});
