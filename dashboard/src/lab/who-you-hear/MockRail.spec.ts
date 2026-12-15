import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import MockRail from "./MockRail.vue";

const row = (wrapper: ReturnType<typeof mount>, label: string) =>
  wrapper.findAll(".tab").find((tab) => tab.find(".tab-label").text() === label)!;

describe("Lab/WhoYouHear mock", () => {
  it("shows no red on a row that only waits, in the inverted marking", () => {
    const wrapper = mount(MockRail, { props: { variant: "inverted", idle: true } });
    expect(wrapper.findAll(".mutecount, .mutespk").map((glyph) => glyph.element.closest(".tab")!.querySelector(".clip")!.textContent)).toEqual(["Welcome copy"]);
  });

  it("B: the lead slot of a waiting row picks it and the header counts it", async () => {
    const wrapper = mount(MockRail, { props: { variant: "lit" } });
    await row(wrapper, "Flaky CI job").find(".toggle").trigger("click");
    expect(wrapper.find(".readout").text()).toContain("Hearing 2");
  });

  it("A: picking a row opens the stage with the mic's row on it", async () => {
    const wrapper = mount(MockRail, { props: { variant: "stage" } });
    await row(wrapper, "Rate limiter").findAll(".act").find((action) => action.text() === "Bring on stage")!.trigger("click");
    expect(wrapper.findAll(".stage .tab-label .clip").map((label) => label.text())).toEqual(["Release checklist", "Rate limiter"]);
  });

  it("C: a third pick sends the longest-seated one away and says so", async () => {
    const wrapper = mount(MockRail, { props: { variant: "seats", picked: ["limits", "ci"] } });
    await row(wrapper, "Endpoint docs").findAll(".act").find((action) => action.text() === "Take a seat")!.trigger("click");
    expect([wrapper.findAll(".seat").map((seat) => seat.text()), wrapper.find(".notice").text()]).toEqual([["RC", "FC", "ED"], "Rate limiter left its seat"]);
  });
});
