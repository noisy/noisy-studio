import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";
import RailSettings from "./RailSettings.vue";
import type { DaemonStatus } from "../types";

const STATUS = { detection_mode: "auto", end_silence_ms: 2000, input_device: "" } as DaemonStatus;
const names = (wrapper: ReturnType<typeof mount>) => wrapper.findAll(".setting-name").map((n) => n.text());

describe("RailSettings", () => {
  beforeEach(() => localStorage.clear());

  it("shows the default controls and sends their changes", async () => {
    const wrapper = mount(RailSettings, { props: { status: STATUS } });
    await wrapper.findAll("button").find((b) => b.text() === "Push to talk")!.trigger("click");
    await wrapper.get("select").trigger("focus");

    expect([names(wrapper), wrapper.emitted("change"), wrapper.emitted("refreshDevices")?.length])
      .toEqual([["Microphone", "Turn detection", "End silence"], [[{ id: "turn", value: "ptt" }]], 1]);
  });

  it("adds a chosen control and remembers the choice per browser", async () => {
    const wrapper = mount(RailSettings, { props: { status: STATUS } });
    await wrapper.get(".choose").trigger("click");
    await wrapper.findAll(".chooser label").find((l) => l.text() === "Language")!.get("input").setValue(true);

    expect(names(mount(RailSettings, { props: { status: STATUS } }))).toEqual(["Microphone", "Language", "Turn detection", "End silence"]);
  });

  it("says when End silence applies while push to talk is on", () => {
    const wrapper = mount(RailSettings, { props: { status: { ...STATUS, detection_mode: "ptt" } as DaemonStatus } });

    expect(wrapper.get(".setting-notice").text()).toBe("Applies only when Turn detection is Auto or in a real-time session.");
  });
});
