import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";
import { useSettingsNav } from "../composables/useSettingsNav";
import type { DaemonStatus } from "../types";
import DashboardFooter from "./DashboardFooter.vue";
import SettingsView from "./SettingsView.vue";

const footer = (attention?: string[], offline = false) =>
  mount(DashboardFooter, { props: { status: { mode: "live", queued: 0, attention } as DaemonStatus, offline } });
const said = (wrapper: ReturnType<typeof footer>) => ({
  corner: wrapper.get(".state").text(),
  fix: wrapper.find(".fix").exists() ? wrapper.get(".fix").text() : null,
  buttons: wrapper.findAll(".problem button").map((b) => b.text()),
});

describe("DashboardFooter", () => {
  beforeEach(() => { useSettingsNav().open.value = false; });

  it.each([
    { what: "nothing is open", attention: [], offline: false, corner: "Ready" },
    { what: "an older daemon says nothing", attention: undefined, offline: false, corner: "Ready" },
    { what: "a newer daemon names a problem this build cannot explain", attention: ["from_the_future"], offline: false, corner: "Ready" },
    { what: "the service is gone", attention: ["no_microphone"], offline: true, corner: "Connection lost" },
  ])("asks for nothing while $what", ({ attention, offline, corner }) => {
    expect(said(footer(attention, offline))).toEqual({ corner, fix: null, buttons: [] });
  });

  it("names the problem, says what to do and opens the place, even over an open Settings", async () => {
    const wrapper = footer(["input_monitoring_missing"]);
    const settings = mount(SettingsView, { props: { apiKeyHint: "" }, shallow: true });
    const tab = () => settings.get('.tabbtn[aria-pressed="true"]').text();
    const before = tab();
    await wrapper.get(".go").trigger("click");

    expect([said(wrapper), useSettingsNav().open.value, before, tab()]).toEqual([
      { corner: "Shortcuts are off", fix: "Allow Input Monitoring, so your shortcuts work in every app.", buttons: ["Shortcuts"] },
      true, "Audio", "Hotkeys",
    ]);
  });

  it("goes back to Ready by itself once the problem is gone", async () => {
    const wrapper = footer(["no_microphone"]);
    const during = wrapper.get(".state").text();
    await wrapper.setProps({ status: { mode: "live", attention: [] as string[] } as DaemonStatus });

    expect([during, said(wrapper)]).toEqual(["No microphone", { corner: "Ready", fix: null, buttons: [] }]);
  });

  it("reaches every open problem, and stays on a real one when some go away", async () => {
    const wrapper = footer(["no_microphone", "history_unsaved"]);
    const corners = [said(wrapper).corner];
    for (let i = 0; i < 2; i++) {
      await wrapper.get(".next").trigger("click");
      corners.push(said(wrapper).corner);
    }
    await wrapper.get(".next").trigger("click");
    await wrapper.setProps({ status: { attention: ["no_microphone"] } as DaemonStatus });

    expect([corners, said(wrapper)]).toEqual([
      ["No microphone", "History not saved", "No microphone"],
      { corner: "No microphone", fix: expect.stringContaining("Connect a microphone"), buttons: ["Audio settings"] },
    ]);
  });
});
