import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";
import RailSettings from "./RailSettings.vue";
import SettingsView from "./SettingsView.vue";
import { useSettingsNav } from "../composables/useSettingsNav";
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

  it("folds by its title, which carries the arrow and no count", async () => {
    const fold = mount(RailSettings, { props: { status: STATUS } }).get(".fold");
    const folded = [fold.text(), fold.attributes("aria-expanded")];
    await fold.trigger("click");

    expect([folded, [fold.text(), fold.attributes("aria-expanded")]]).toEqual([["Audio settings▸", "false"], ["Audio settings▾", "true"]]);
  });

  it("asks for Settings › Audio from its cog", async () => {
    const nav = useSettingsNav();
    nav.open.value = false;
    await mount(RailSettings, { props: { status: STATUS } }).get('button[aria-label="Open Settings › Audio"]').trigger("click");

    expect([nav.open.value, nav.takeRequestedTab()]).toEqual([true, "AUDIO"]);
  });

  it("Settings opens on the tab asked for, else on its first", () => {
    const active = () => mount(SettingsView, { props: { apiKeyHint: "····kRc9" }, shallow: true }).get('.tabbtn[aria-pressed="true"]').text();
    useSettingsNav().openAt("SYSTEM");

    expect([active(), active()]).toEqual(["System", "Audio"]);
  });

  it("says when End silence applies while push to talk is on", () => {
    const wrapper = mount(RailSettings, { props: { status: { ...STATUS, detection_mode: "ptt" } as DaemonStatus } });

    expect(wrapper.get(".setting-notice").text()).toBe("Applies only when Turn detection is Auto.");
  });
});
