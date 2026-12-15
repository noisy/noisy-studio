import { ref, shallowRef } from "vue";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import type { DaemonStatus } from "../types";
import { createIntents } from "./useIntents";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

function setup() {
  const offline = ref(false);
  const replica = shallowRef(Object.freeze({ language: "en" }) as DaemonStatus);
  const report = vi.fn();
  const intents = createIntents(replica, offline, report, vi.fn());
  const post = vi.fn(async (_value: string) => {});
  function choose(language: string) {
    return intents.run({ policy: "queue", key: "language", label: "Language",
      preview: () => ({ language }), confirms: s => s.language === language, send: () => post(language) });
  }
  function apply(language: string) {
    replica.value = { ...replica.value, language };
    offline.value = false;
    intents.applied();
  }
  return { ...intents, apply, offline, report, choose, post, replica };
}

it("keeps the preview over unrelated snapshots until confirmed", async () => {
  const s = setup();
  const result = s.choose("pl");
  expect(s.replica.value.language).toBe("en");
  await vi.advanceTimersByTimeAsync(1);
  s.apply("it");
  expect([s.status.value?.language, s.labels.value]).toEqual(["pl", ["Language"]]);
  s.apply("pl");
  expect(await result).toBe(true);
  s.apply("de");
  expect([s.status.value?.language, s.labels.value]).toEqual(["de", []]);
});

it("queues only the latest choice offline, refuses one-shot commands, and replays once", async () => {
  const s = setup();
  s.offline.value = true;
  const send = vi.fn();
  await s.run({ key: "stop", label: "Stop", policy: "refuse", send });
  expect(s.failure.value).toContain("offline");
  s.choose("de");
  const latest = s.choose("pl");
  await vi.advanceTimersByTimeAsync(60000);
  expect([s.status.value?.language, s.post.mock.calls]).toEqual(["pl", []]);
  s.apply("en");
  s.apply("pl");
  expect(await latest).toBe(true);
  expect([send.mock.calls, s.post.mock.calls]).toEqual([[], [["pl"]]]);
});

it("serializes writes and skips superseded choices even if an old reply is lost", async () => {
  const s = setup();
  s.post.mockImplementationOnce(() => new Promise(() => {}));
  s.choose("de");
  s.choose("it");
  const latest = s.choose("pl");
  expect(s.post.mock.calls).toEqual([["de"]]);
  await vi.advanceTimersByTimeAsync(3001);
  s.apply("pl");
  expect(await latest).toBe(true);
  expect(s.post.mock.calls).toEqual([["de"], ["pl"]]);
  expect(s.report).not.toHaveBeenCalled();
});

it.each(["refused", "unanswered", "unconfirmed"])("rolls back to the latest snapshot when %s", async mode => {
  const s = setup();
  if (mode === "refused") s.post.mockRejectedValueOnce(new Error("Unavailable"));
  if (mode === "unanswered") s.post.mockImplementationOnce(() => new Promise(() => {}));
  const result = s.choose("pl");
  s.apply("de");
  await vi.advanceTimersByTimeAsync(3000);
  expect([await result, s.status.value?.language, s.labels.value]).toEqual([false, "de", []]);
  expect(s.report).toHaveBeenCalledOnce();
});

it("a superseded confirmation timer cannot resend a newer write", async () => {
  const s = setup();
  s.choose("it");
  await vi.advanceTimersByTimeAsync(100);
  s.post.mockImplementationOnce(() => new Promise(() => {}));
  s.choose("pl");
  await vi.advanceTimersByTimeAsync(2901);
  s.apply("it");
  expect(s.post.mock.calls).toEqual([["it"], ["pl"]]);
});

it("never hides an unrelated refusal during an automatic renewal", async () => {
  const s = setup();
  s.offline.value = true;
  await s.run({ key: "stop", label: "Stop", policy: "refuse", send: vi.fn() });
  s.apply("en");
  await s.run({ key: "hold", label: "Hold", policy: "refuse", send: vi.fn() });
  expect(s.failure.value).toContain("Stop");
});

it("ignores a double-click silently while the first click is on its way", async () => {
  const s = setup();
  const send = vi.fn(() => new Promise(() => {}));
  void s.run({ key: "stop", label: "Stop", policy: "refuse", send });
  const again = await s.run({ key: "stop", label: "Stop", policy: "refuse", send });
  expect([again, send.mock.calls.length, s.failure.value, s.report.mock.calls]).toEqual([false, 1, "", []]);
});

it("names the action still running when another one shares its key", async () => {
  const s = setup();
  void s.run({ key: "backlog", label: "Catch up", policy: "refuse", send: () => new Promise(() => {}) });
  await s.run({ key: "backlog", label: "Skip unheard", policy: "refuse", send: vi.fn() });
  expect(s.failure.value).toBe("Skip unheard · Catch up is still in progress.");
});

it("rejects a repeated inline request without a stale or reported error", async () => {
  const s = setup();
  s.offline.value = true;
  await s.run({ key: "stop", label: "Stop", policy: "refuse", send: vi.fn() });
  s.offline.value = false;
  s.report.mockClear();
  void s.request("Save", () => new Promise(() => {}));
  await expect(s.request("Save", vi.fn())).rejects.toThrow("still in progress");
  expect(s.report).not.toHaveBeenCalled();
});

it("leaves an inline form's failure to the form and the ticker, not the corner notice", async () => {
  const s = setup();
  const refusal = new Error("HTTP 500");
  await expect(s.request("Speech engines", () => Promise.reject(refusal))).rejects.toBe(refusal);
  s.offline.value = true;
  await expect(s.request("Speech engines", vi.fn())).rejects.toThrow("offline");
  expect([s.failure.value, s.report.mock.calls]).toEqual(["", [
    ["command_error", "Speech engines · Request failed. Check the details and retry."],
    ["command_error", expect.stringContaining("Speech engines · Voice service offline")],
  ]]);
});

it("accepts a changed snapshot even when the preference reply never arrives", async () => {
  const s = setup();
  s.post.mockImplementationOnce(() => new Promise(() => {}));
  const result = s.choose("pl");
  s.apply("pl");
  expect(s.labels.value).toEqual([]);
  expect(await result).toBe(true);
  await vi.advanceTimersByTimeAsync(4000);
  expect(s.report).not.toHaveBeenCalled();
});

it("does not mistake unchanged state for acceptance of a failed write", async () => {
  const s = setup();
  s.post.mockRejectedValueOnce(new Error("Storage unavailable"));
  const result = s.choose("en");
  s.apply("en");
  expect(await result).toBe(false);
  expect(s.failure.value).toContain("Storage unavailable");
});
