import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import RealtimeToggle from "./RealtimeToggle.vue";

const mountWith = (props: Partial<{ here: boolean; elsewhere: string; disabled: boolean }>) =>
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
});
