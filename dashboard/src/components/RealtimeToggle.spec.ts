import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import RealtimeToggle from "./RealtimeToggle.vue";
import type { RealtimeMeter } from "../composables/useRealtimeFront";

type Props = Partial<{ here: boolean; parked: boolean; disabled: boolean; meter: RealtimeMeter; closingIn: number | null }>;
const mountWith = (props: Props) => mount(RealtimeToggle, { props: { here: false, disabled: false, ...props } });

describe("RealtimeToggle", () => {
  it.each([
    { name: "starts a live session", props: {}, label: "⚡ Start live session", emits: "start" },
    { name: "wakes its parked session", props: { here: true, parked: true }, label: "⚡ Resume live session", emits: "start" },
    { name: "ends the session it is in", props: { here: true }, label: "■ End live session", emits: "stop" },
  ])("$name", async ({ props, label, emits }) => {
    const wrapper = mountWith(props);

    await wrapper.find("button").trigger("click");

    expect({ label: wrapper.find("button").text(), emitted: Object.keys(wrapper.emitted()).filter((n) => n !== "click") })
      .toEqual({ label, emitted: [emits] });
  });

  it("says who answers while live - Grok, with the reasoning model in the background - before and after the first report", () => {
    const role = (props: Props) => mountWith(props).find(".role");
    const meter = { contextTokens: 4_000, contextLimitTokens: 128_000, minutes: 0.8, costUsd: 0.06 };

    expect([role({ here: true }).text(), role({ here: true, meter }).text(), role({}).exists()]).toEqual([
      "Grok answers live · the reasoning model works in the background", "Grok answers live · the reasoning model works in the background", false]);
  });

  it("counts down an unused session's last minute in place of the meter, with Keep open", async () => {
    const wrapper = mountWith({ here: true, meter: { contextTokens: 4_000, contextLimitTokens: 128_000, minutes: 9, costUsd: 0.72 }, closingIn: 42 });

    await wrapper.get(".closing button").trigger("click");

    expect([wrapper.get(".closing span").text(), wrapper.find(".meter").exists(), Object.keys(wrapper.emitted()).filter((n) => n !== "click")]).toEqual([
      "Closes in 0:42 unless used", false, ["keep"]]);
  });

  it("lets a parked session be ended without taking the mic", async () => {
    const wrapper = mountWith({ here: true, parked: true });

    await wrapper.get(".role.parked button").trigger("click");

    expect(Object.keys(wrapper.emitted()).filter((n) => n !== "click")).toEqual(["stop"]);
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
