import { beforeEach, describe, expect, it } from "vitest";
import { nextZoom, startUiZoom, zoomDirection } from "./uiZoom";

describe("dashboard zoom", () => {
  beforeEach(() => localStorage.clear());

  it.each([
    [{ key: "=", metaKey: true }, 1], [{ key: "+", ctrlKey: true }, 1], [{ key: "-", metaKey: true }, -1],
    [{ key: "0", metaKey: true }, 0], [{ key: "=" }, null], [{ key: "=", metaKey: true, altKey: true }, null],
  ])("reads %o as %s", (event, direction) => {
    expect(zoomDirection({ metaKey: false, ctrlKey: false, altKey: false, ...event })).toBe(direction);
  });

  it("steps through the zoom levels, stops at the ends and resets to actual size", () => {
    expect([nextZoom(1, 1), nextZoom(1, -1), nextZoom(2, 1), nextZoom(0.67, -1), nextZoom(1.5, 0)]).toEqual([1.1, 0.9, 2, 0.67, 1]);
  });

  it("zooms the page with the shortcut and remembers it for the next start", () => {
    const root = document.createElement("div");
    const target = new EventTarget() as Window;
    startUiZoom(root, target);
    target.dispatchEvent(new KeyboardEvent("keydown", { key: "=", metaKey: true }));
    target.dispatchEvent(new KeyboardEvent("keydown", { key: "=", metaKey: true }));
    const zoomedTo = root.style.zoom;

    const reopened = document.createElement("div");
    startUiZoom(reopened, new EventTarget() as Window);

    expect([zoomedTo, reopened.style.zoom]).toEqual(["1.25", "1.25"]);
  });
});
