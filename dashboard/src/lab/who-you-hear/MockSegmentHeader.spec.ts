import { mount, type VueWrapper } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Placement } from "./MockSegmentHeader.vue";
import MockStageWindow from "./MockStageWindow.vue";
import { CANDIDATES, nameById } from "./names";

type Wrapper = VueWrapper<InstanceType<typeof MockStageWindow>>;
const PICKED = nameById("picked");
const mountE = (placement: Placement, name = PICKED) => mount(MockStageWindow, { props: { placement, name, badges: 3 }, attachTo: document.body }) as Wrapper;
const row = (wrapper: Wrapper, label: string) => wrapper.findAll(".tab").find((tab) => tab.find(".tab-label .clip").text() === label)!;
const inSet = (wrapper: Wrapper) => wrapper.findAll(".stage .tab-label .clip").map((label) => label.text());
const member = (wrapper: Wrapper, label: string) => wrapper.findAll(".egroup .member").find((badge) => badge.attributes("title")?.startsWith(label))!;
const pickFromList = (wrapper: Wrapper, label: string) => wrapper.findAll(".pickrow").find((item) => item.find(".clip").text() === label)!.trigger("click");
const BADGED: Placement[] = ["in-segment", "under", "two-line"];
const ALL: Placement[] = [...BADGED, "stack"];

describe("Lab/WhoYouHear E: the members on the middle segment", () => {
  it.each(ALL)("%s: keeps Focus | middle | ADHD, with every badge inside the middle segment", (placement) => {
    const wrapper = mountE(placement);
    const badges = wrapper.findAll(".egroup .member");
    expect([wrapper.findAll(".switch > *").map((part) => part.attributes("data-mode")), badges.length > 0, badges.every((badge) => badge.element.closest(".seg"))]).toEqual([["focus", "stage", "adhd"], true, true]);
    wrapper.unmount();
  });

  it.each(BADGED)("%s: adds with the segment's + and removes with a badge's ✕", async (placement) => {
    const wrapper = mountE(placement);
    await wrapper.find(".egroup .addone").trigger("click");
    await pickFromList(wrapper, "Export to PDF");
    await member(wrapper, "Rate limiter").find(".unstage").trigger("click");
    expect(inSet(wrapper)).toEqual(["Release checklist", "Export to PDF"]);
    wrapper.unmount();
  });

  it("stack: a click picks the mode first; then it opens the members, with ✕ and the add list", async () => {
    const wrapper = mountE("stack");
    await wrapper.find("[data-mode=focus]").trigger("click");
    await wrapper.find(".egroup .seg").trigger("click");
    const openedOnModeClick = wrapper.find(".pop").exists();
    await wrapper.find(".egroup .seg").trigger("click");
    await wrapper.findAll(".poprow").find((item) => item.text().includes("Rate limiter"))!.find(".popx").trigger("click");
    await pickFromList(wrapper, "Export to PDF");
    expect([openedOnModeClick, inSet(wrapper)]).toEqual([false, ["Release checklist", "Export to PDF"]]);
    wrapper.unmount();
  });

  it.each(ALL)("%s: shows the conversation heard via the mic as a dashed badge", async (placement) => {
    const wrapper = mountE(placement);
    await row(wrapper, "Flaky CI job").trigger("click");
    expect(wrapper.find(".egroup .member.guest").attributes("title")).toBe("Flaky CI job - Not picked · heard via the mic");
    wrapper.unmount();
  });

  it.each(BADGED)("%s: dims the badges and disables + while Focus is on", async (placement) => {
    const wrapper = mountE(placement);
    await wrapper.find("[data-mode=focus]").trigger("click");
    expect([wrapper.find(".egroup .track").classes(), wrapper.find(".egroup .addone").attributes("disabled"), wrapper.find(".unstage").exists()]).toEqual([expect.arrayContaining(["off"]), "", false]);
    wrapper.unmount();
  });

  it("renames the mode everywhere it is named: switch, section, row action and pane", async () => {
    const earshot = nameById("earshot");
    const wrapper = mountE("in-segment", earshot);
    const action = row(wrapper, "Endpoint docs").findAll(".act").map((a) => a.text());
    await row(wrapper, "Flaky CI job").trigger("click");
    expect([wrapper.find(".segname").text(), wrapper.find(".stage .head > span:nth-child(2)").text(), action, wrapper.find(".stageline .why").text()]).toEqual(["Earshot", "In earshot", ["Keep in earshot"], "Out of earshot · heard via the mic"]);
    wrapper.unmount();
  });

  it("keeps every candidate distinct from Stage, which stays reserved", () => {
    expect(CANDIDATES.map((name) => name.label).filter((label) => /stage/i.test(label))).toEqual([]);
  });
});
