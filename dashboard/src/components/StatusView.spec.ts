import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, expect, it, vi } from "vitest";
import StatusView from "./StatusView.vue";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("reports a refused speech test in each affected cell", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(Response.json({
    tests: [{file: "sample-1.wav", seconds: 1, expected: "one"}],
  })).mockResolvedValue({ok:false}));
  const w = mount(StatusView);
  await flushPromises();
  await w.get("button").trigger("click");
  await flushPromises();
  expect(w.findAll(".fail-detail").map(d => d.text())).toEqual([
    expect.stringContaining("batchSpeech test refused"), expect.stringContaining("liveSpeech test refused"),
  ]);
  w.unmount();
});

it("runs every recording a few at a time, each within its own time limit", async () => {
  vi.useFakeTimers();
  let open = 0;
  let peak = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url === "/tests/speech") {
      return Response.json({ tests: [1, 2, 3, 4].map(n => ({ file: `sample-${n}.wav`, seconds: 1, expected: "one" })) });
    }
    peak = Math.max(peak, ++open);
    await new Promise(resolve => setTimeout(resolve, 20000)); // 8 runs of 20 s: far past one 30 s limit
    open--;
    return Response.json({ ok: true, ratio: 1 });
  }));
  const w = mount(StatusView);
  await flushPromises();
  await w.get("button").trigger("click");
  const queued = w.findAll(".meta").filter(m => m.text() === "queued").length;
  await vi.advanceTimersByTimeAsync(25000); // some runs are done, others still queued
  const locked = w.get("button").attributes("disabled") !== undefined;
  await vi.advanceTimersByTimeAsync(55000);

  expect([peak, queued, locked, w.findAll(".chip.ok").length, w.findAll(".fail-detail").length, w.get("button").attributes("disabled")])
    .toEqual([3, 5, true, 8, 0, undefined]);
  w.unmount();
});
