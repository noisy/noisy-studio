import { flushPromises, mount } from "@vue/test-utils";
import { expect, it, vi } from "vitest";
import SignalPath from "./SignalPath.vue";

vi.mock("../api/client", () => ({
  getProviders: async () => ({ catalog: [], active: { stt: "grok", tts: "grok" } }),
  setProviders: async () => { throw new Error('{"error":"Download first"}'); },
}));

it("keeps the active provider and shows the reason for a refused switch", async () => {
  const w = mount(SignalPath);
  await flushPromises();
  await w.get(".pill").trigger("click");
  await flushPromises();
  expect(w.get(".pill").text()).toContain("GROK");
  expect(w.get('[role="alert"]').text()).toBe("Download first");
  w.unmount();
});
