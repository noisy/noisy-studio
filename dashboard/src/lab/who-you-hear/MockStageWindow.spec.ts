import { mount, type VueWrapper } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import MockStageWindow from "./MockStageWindow.vue";

type Wrapper = VueWrapper<InstanceType<typeof MockStageWindow>>;
const row = (wrapper: Wrapper, label: string) => wrapper.findAll(".tab").find((tab) => tab.find(".tab-label .clip").text() === label)!;
const act = (wrapper: Wrapper, label: string, action: string) => row(wrapper, label).findAll(".act").find((a) => a.text() === action)!.trigger("click");
const onStage = (wrapper: Wrapper) => wrapper.findAll(".stage .tab-label .clip").map((label) => label.text());
const badges = (wrapper: Wrapper) => wrapper.findAll(".member:not(.guest)").map((badge) => badge.attributes("title")!.split(" - ")[0]);

describe("Lab/WhoYouHear D: Focus | Stage | ADHD", () => {
  it("orders the switch Focus | Stage | ADHD; leaving Stage hides the stage and closes the picker", async () => {
    const wrapper = mount(MockStageWindow, { attachTo: document.body });
    const modes = wrapper.findAll(".mode");
    await wrapper.find(".addone").trigger("click");
    await modes[0].trigger("click");
    expect([modes.map((m) => m.text()), wrapper.find(".stage").exists(), wrapper.find(".picker").exists()]).toEqual([["Focus", "Stage", "ADHD"], false, false]);
    wrapper.unmount();
  });

  it("brings a row on stage three ways: its hover action, a drag onto the stage, the header's +", async () => {
    const wrapper = mount(MockStageWindow, { attachTo: document.body });
    await act(wrapper, "Endpoint docs", "Bring on stage");
    await row(wrapper, "Flaky CI job").trigger("dragstart");
    await wrapper.find(".stage").trigger("dragover");
    await wrapper.find(".stage").trigger("drop");
    await wrapper.find(".addone").trigger("click");
    await wrapper.findAll(".pickrow").find((item) => item.find(".clip").text() === "Export to PDF")!.trigger("click");
    expect([onStage(wrapper), badges(wrapper)]).toEqual([
      ["Release checklist", "Rate limiter", "Endpoint docs", "Flaky CI job", "Export to PDF"],
      ["Release checklist", "Rate limiter", "Endpoint docs", "Flaky CI job", "Export to PDF"],
    ]);
    wrapper.unmount();
  });

  it("takes a row off stage three ways: Leave stage, a drag back to the projects, the badge's ✕", async () => {
    const wrapper = mount(MockStageWindow, { props: { stage: ["release", "limits", "docs", "ci"] } });
    await act(wrapper, "Rate limiter", "Leave stage");
    await row(wrapper, "Endpoint docs").trigger("dragstart");
    await wrapper.find(".projects").trigger("dragover");
    await wrapper.find(".projects").trigger("drop");
    await wrapper.findAll(".member").find((badge) => badge.attributes("title")!.startsWith("Flaky CI job"))!.find(".unstage").trigger("click");
    expect([onStage(wrapper), badges(wrapper)]).toEqual([["Release checklist"], ["Release checklist"]]);
  });

  it("lists a hand-muted conversation in the picker but never lets it on", async () => {
    const wrapper = mount(MockStageWindow);
    await wrapper.find(".addone").trigger("click");
    const muted = wrapper.findAll(".pickrow").find((item) => item.find(".clip").text() === "Welcome copy")!;
    expect(muted.attributes("disabled")).toBeDefined();
  });

  it("opens a row off stage without staging it: the mic follows, the pane offers the stage", async () => {
    const wrapper = mount(MockStageWindow);
    await row(wrapper, "Flaky CI job").trigger("click");
    expect([
      onStage(wrapper),
      row(wrapper, "Flaky CI job").classes(),
      wrapper.find(".member.guest").attributes("title"),
      wrapper.find(".stageline .why").text(),
      wrapper.find(".join").text(),
    ]).toEqual([
      ["Release checklist", "Rate limiter"],
      expect.arrayContaining(["mic", "viewing"]),
      "Flaky CI job - heard because the mic is here, not on stage",
      "Off stage · heard via the mic",
      "Bring on stage",
    ]);
  });

  it("joins the stage from the pane: the row moves up and the outline badge fills in", async () => {
    const wrapper = mount(MockStageWindow, { props: { open: "ci" } });
    await wrapper.find(".join").trigger("click");
    expect([onStage(wrapper), wrapper.find(".member.guest").exists(), wrapper.find(".stageline .why").text()]).toEqual([
      ["Release checklist", "Rate limiter", "Flaky CI job"],
      false,
      "On stage",
    ]);
  });

  it("plays one clip at a time and parks a message from a conversation off stage", async () => {
    const wrapper = mount(MockStageWindow);
    const [next, message] = wrapper.findAll(".demo button");
    await next.trigger("click");
    await message.trigger("click"); // the demo's first message comes from "Endpoint docs", off stage
    expect([wrapper.findAll(".eq:not(.next)").length, wrapper.find(".playing").text(), row(wrapper, "Endpoint docs").find(".waitcount").text()]).toEqual([1, "Playing: Rate limiter", "1"]);
  });
});
