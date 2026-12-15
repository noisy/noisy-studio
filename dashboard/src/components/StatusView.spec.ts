import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, expect, it, vi } from "vitest";
import StatusView from "./StatusView.vue";

afterEach(() => vi.unstubAllGlobals());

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
