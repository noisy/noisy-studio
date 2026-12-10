import { beforeEach, describe, expect, it } from "vitest";
import { DEFAULT_RAIL_CONTROLS, useRailControls } from "./useRailControls";

describe("useRailControls", () => {
  beforeEach(() => localStorage.clear());

  it.each([["nothing stored", null], ["damaged storage", "{not json"]])("starts from the default with %s", (_, stored) => {
    if (stored) localStorage.setItem("noisy.layout.railControls", stored);
    expect(useRailControls().chosen.value).toEqual(DEFAULT_RAIL_CONTROLS);
  });

  it("drops controls that no longer exist", () => {
    localStorage.setItem("noisy.layout.railControls", JSON.stringify(["language", "retired-control"]));
    expect(useRailControls().chosen.value).toEqual(["language"]);
  });
});
