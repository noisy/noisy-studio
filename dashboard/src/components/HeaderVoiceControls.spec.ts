import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import HeaderVoiceControls from "./HeaderVoiceControls.vue";
import type { DaemonStatus } from "../types";

const status = (patch: Partial<DaemonStatus>) => ({ detection_mode: "auto", muted: false, ptt_held: false, voice_muted: false, ...patch }) as DaemonStatus;
const mic = (w: ReturnType<typeof mount>) => w.get("button.mic");
// The meter draws on a canvas, which the test DOM does not provide.
const global = { stubs: { Oscilloscope: true } };

describe("HeaderVoiceControls", () => {
  it("draws the global talk hotkey on the mic button: toggle first, else hold, else nothing", () => {
    const keyOf = (hotkeys: DaemonStatus["hotkeys"]) =>
      mount(HeaderVoiceControls, { props: { status: status({ hotkeys }), offline: false, level: 0 }, global }).find("button.mic .keycap");
    const hk = (bindings: Record<string, string>) => ({ configured: true, permission: "granted", armed: true, bindings, stored: {} }) as DaemonStatus["hotkeys"];

    expect([keyOf(hk({ toggle: "F15", hold: "F8" })).text(), keyOf(hk({ hold: "ctrl+alt+h" })).text(), keyOf(hk({})).exists()]).toEqual(["F15", "⌃⌥H", false]);
  });


  it("mutes the mic with a click in Auto", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({}), offline: false, level: 0.4 }, global });
    expect(mic(w).text()).toBe("Mute mic");
    await mic(w).trigger("click");
    expect(w.emitted("toggleMute")).toHaveLength(1);
  });

  it("shows real-time as a mode, even in push to talk, and a click still mutes", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({ detection_mode: "ptt", realtime_agent: "mri" }), offline: false, level: 0.4 }, global });
    const before = [mic(w).text(), mic(w).classes("live")];
    await mic(w).trigger("click");
    await w.setProps({ status: status({ realtime_agent: "mri", muted: true }) });

    expect([before, w.emitted("toggleMute"), mic(w).text()]).toEqual([["⚡ Real-time", true], [[]], "Mic muted"]);
  });

  it("turns the same slot into Hold to talk in push to talk, with no mute", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({ detection_mode: "ptt" }), offline: false, level: 0.4 }, global });
    expect(mic(w).text()).toBe("Hold to talk");
    await mic(w).trigger("pointerdown");
    await mic(w).trigger("pointerup");
    await mic(w).trigger("click");
    expect(w.emitted("pttStart")).toHaveLength(1);
    expect(w.emitted("pttStop")).toHaveLength(1);
    expect(w.emitted("toggleMute")).toBeUndefined();
    await w.setProps({ status: status({ detection_mode: "ptt", ptt_held: true }) });
    expect(mic(w).text()).toBe("◉ On air");
  });

  it("ends the hold on release even when the mic got muted mid-hold", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({ detection_mode: "ptt" }), offline: false, level: 0.4 }, global });
    await mic(w).trigger("pointerdown");
    await w.setProps({ status: status({ detection_mode: "ptt", muted: true }) });
    await mic(w).trigger("pointerup");
    expect(w.emitted("pttStop")).toHaveLength(1);
  });

  it("offers an unmute when a mute is left over from Auto, instead of a dead hold button", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({ detection_mode: "ptt", muted: true }), offline: false, level: 0.4 }, global });
    expect(mic(w).text()).toBe("Mic muted");
    await mic(w).trigger("pointerdown");
    await mic(w).trigger("click");
    expect(w.emitted("pttStart")).toBeUndefined();
    expect(w.emitted("toggleMute")).toHaveLength(1);
  });

  it("mutes all agents from the output group and lets preferences queue offline", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({ voice_muted: true }), offline: false, level: 0 }, global });
    const agents = w.get("button.agents");
    expect(agents.text()).toBe("Agents muted");
    await agents.trigger("click");
    expect(w.emitted("toggleAgentsMute")).toHaveLength(1);
    await w.setProps({ offline: true });
    await agents.trigger("click");
    await mic(w).trigger("click");
    expect(w.emitted("toggleAgentsMute")).toHaveLength(2);
    expect(w.emitted("toggleMute")).toHaveLength(1);
    await w.setProps({ status: status({ detection_mode: "ptt" }) });
    expect(mic(w).text()).toBe("Mic offline");
    expect(mic(w).attributes("disabled")).toBe("");
  });

  it("says Muting… in amber, never the red mute, until the daemon confirms it", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({}), offline: true, level: 0.4, micPending: true }, global });
    const look = () => [mic(w).text(), mic(w).classes("muted"), mic(w).attributes("aria-pressed")];
    const queued = [...look(), mic(w).classes("muting"), mic(w).attributes("title")];
    await mic(w).trigger("click"); // a click while pending asks for the opposite
    await w.setProps({ offline: false, status: status({ muted: true }), micPending: null });
    const confirmed = look();
    await w.setProps({ micPending: false });

    expect([queued, w.emitted("toggleMute"), confirmed, look()]).toEqual([
      ["Muting…", false, "false", true, expect.stringContaining("queued")], [[]],
      ["Mic muted", true, "true"], ["Unmuting…", false, "true"],
    ]);
  });

  it("switches who you hear among Focus, Pinned and ADHD, ADHD when the daemon has not said", async () => {
    const w = mount(HeaderVoiceControls, { props: { status: status({}), offline: false, level: 0 }, global });
    const lit = () => w.findAll("button[data-mode]").filter((b) => b.attributes("aria-pressed") === "true").map((b) => b.text());
    const press = (mode: string) => w.get(`button[data-mode="${mode}"]`).trigger("click");
    const before = [w.findAll("button[data-mode]").map((b) => b.text()), lit()];

    await press("adhd"); // already on: nothing to switch
    await press("focus");
    await w.setProps({ status: status({ listening_mode: "focus" }) });
    await press("pinned");
    await w.setProps({ status: status({ listening_mode: "pinned" }) });

    expect([before, w.emitted("listeningMode"), lit()]).toEqual([[["Focus", "Pinned", "ADHD"], ["ADHD"]], [["focus"], ["pinned"]], ["Pinned"]]);
  });

  describe("the pinned conversations, inside the middle segment", () => {
    const names = ["release", "limits", "docs", "export", "ci"];
    const world = (patch: Partial<DaemonStatus>) => status({
      listening_mode: "pinned", active_agent: "release", pinned_agents: ["release", "limits"],
      agents: Object.fromEntries(names.map((name, index) => [name, index])), agent_labels: {},
      agents_meta: Object.fromEntries(names.map((name, index) => [name, { label: `${name} notes`, online: true, activated_at: index, offline_since: null, project: index < 3 ? "atlas" : null }])),
      ...patch,
    });
    const header = (patch: Partial<DaemonStatus> = {}, badgeSlots = 4) =>
      mount(HeaderVoiceControls, { props: { status: world(patch), offline: false, level: 0, badgeSlots }, global, attachTo: document.body });
    const badges = (w: ReturnType<typeof mount>) => w.findAll(".pinbadge[data-pin]").map((b) => [b.attributes("data-pin"), b.classes("mic")]);
    const segmentWidth = (w: ReturnType<typeof mount>) => parseInt(w.get(".pinseg").attributes("style")!.match(/width: (\d+)px/)![1], 10);

    it("shows a badge per pin with the mic's marked, and no dashed badge while the mic is on a pinned one", () => {
      const w = header();

      expect([badges(w), w.get(".pinbadge[data-pin=release]").text(), w.find(".pinbadge.guest").exists()]).toEqual([
        [["release", true], ["limits", false]], "RN ✕", false]);
      w.unmount();
    });

    it("shows the mic's conversation dashed when it is not pinned: heard via the mic", () => {
      const w = header({ active_agent: "ci" });
      const guest = w.get(".pinbadge.guest");

      expect([guest.attributes("data-guest"), guest.attributes("title"), badges(w)]).toEqual([
        "ci", "ci notes - not pinned · heard via the mic", [["release", false], ["limits", false]]]);
      w.unmount();
    });

    it("is as wide as its content: each badge and the dashed one add their own width", () => {
      const widths = [header({ pinned_agents: [], active_agent: null }), header({ pinned_agents: ["release"] }), header(), header({ active_agent: "ci" })].map((w) => {
        const width = segmentWidth(w);
        w.unmount();
        return width;
      });

      expect(widths.map((width) => width - widths[0])).toEqual([0, 26, 52, 83]);
    });

    it("counts the pins that do not fit, and never hides the mic's", () => {
      const w = header({ pinned_agents: ["limits", "docs", "export", "release"] }, 3);

      expect([badges(w), w.get(".pinbadge.more").text(), w.get(".pinbadge.more").attributes("title")]).toEqual([
        [["limits", false], ["release", true]], "+2", "docs notes, export notes"]);
      w.unmount();
    });

    it("unpins with the ✕ on a badge", async () => {
      const w = header();

      await w.get(".pinbadge[data-pin=limits] .unpin").trigger("click");

      expect([w.emitted("unpin"), w.emitted("listeningMode")]).toEqual([[["limits"]], undefined]);
      w.unmount();
    });

    it("opens a picker of the conversations that are not pinned; a muted one cannot be picked", async () => {
      const w = header({ muted_agents: ["docs"], queued_by_agent: { export: 2 } });

      await w.get(".pinadd").trigger("click");
      const rows = w.findAll(".pickrow").map((row) => [row.get(".pickname").text(), row.attributes("disabled") !== undefined, row.find(".pickcount").exists() ? row.get(".pickcount").text() : "muted"]);
      await w.findAll(".pickrow")[1].trigger("click");

      expect([rows, w.emitted("pin"), w.find(".pinpicker").exists()]).toEqual([
        [["docs notes", true, "muted"], ["export notes", false, "2"], ["ci notes", false, ""]], [["export"]], false]);
      w.unmount();
    });

    it("closes the picker on Escape and on a press outside", async () => {
      const w = header();
      const open = () => w.find(".pinpicker").exists();

      await w.get(".pinadd").trigger("click");
      await w.get(".pinpicker").trigger("keydown", { key: "Escape" });
      const afterEscape = open();
      await w.get(".pinadd").trigger("click");
      document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
      await w.vm.$nextTick();

      expect([afterEscape, open()]).toEqual([false, false]);
      w.unmount();
    });

    it.each(["focus", "adhd"] as const)("keeps only the pins in %s, dimmed and inert, and a click on the segment picks Pinned", async (mode) => {
      const w = header({ listening_mode: mode, active_agent: "ci" });
      const look = [w.get(".pintrack").classes("off"), badges(w).length, w.find(".pinbadge.guest").exists(), w.find(".unpin").exists(), w.find(".pinadd").exists()];

      await w.get(".pinseg").trigger("click");

      expect([look, w.emitted("listeningMode")]).toEqual([[true, 2, false, false, false], [["pinned"]]]);
      w.unmount();
    });

    it.each(["focus", "adhd"] as const)("with nothing pinned is a plain segment in %s, as wide as its neighbours", (mode) => {
      const w = header({ listening_mode: mode, pinned_agents: [], active_agent: "ci" });

      expect([segmentWidth(w), w.get(".pinseg").classes("bare"), w.findAll(".pinbadge, .pinadd").length]).toEqual([62, true, 0]);
      w.unmount();
    });

    it("draws a pinned conversation that was muted by hand in red", () => {
      const w = header({ muted_agents: ["limits"] });

      expect([w.get(".pinbadge[data-pin=limits]").classes("muted"), w.get(".pinbadge[data-pin=limits]").attributes("title")]).toEqual([
        true, "limits notes - pinned, but muted by hand: silent in every mode"]);
      w.unmount();
    });
  });
});
