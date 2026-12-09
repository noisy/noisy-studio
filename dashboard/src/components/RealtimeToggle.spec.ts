import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import RealtimeToggle from "./RealtimeToggle.vue";
import type { RealtimeMeter } from "../composables/useRealtimeFront";

const mountWith = (props: Partial<{ here: boolean; elsewhere: string; disabled: boolean; meter: RealtimeMeter }>) =>
  mount(RealtimeToggle, { props: { here: false, elsewhere: "", disabled: false, ...props } });

describe("RealtimeToggle", () => {
  it.each([
    { name: "starts a live session", props: {}, label: "⚡ Talk live with Grok", emits: "start" },
    { name: "moves Grok from another conversation", props: { elsewhere: "mri" }, label: "⚡ Move Grok live here", emits: "start" },
    { name: "ends the session it is in", props: { here: true }, label: "■ End live session", emits: "stop" },
  ])("$name", async ({ props, label, emits }) => {
    const wrapper = mountWith(props);

    await wrapper.find("button").trigger("click");

    expect({ label: wrapper.find("button").text(), emitted: Object.keys(wrapper.emitted()).filter((n) => n !== "click") })
      .toEqual({ label, emitted: [emits] });
  });

  it("does nothing while the voice service is offline", async () => {
    const wrapper = mountWith({ disabled: true });

    await wrapper.find("button").trigger("click");

    expect(wrapper.emitted("start")).toBeUndefined();
  });

  it("shows how full Grok's context is while live, in amber past three quarters", () => {
    const meter = (contextTokens: number) =>
      mountWith({ here: true, meter: { contextTokens, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 } });

    expect([meter(23_400), meter(104_000)].map((w) => ({
      text: w.find(".numbers").text(), warn: w.find(".meter").classes("warn"),
    }))).toEqual([
      { text: "Context ≈ 23k / 128k tokens4.2 min · $0.34", warn: false },
      { text: "Context ≈ 104k / 128k tokens4.2 min · $0.34", warn: true },
    ]);
  });
});
