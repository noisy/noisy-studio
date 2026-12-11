import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, it, vi } from "vitest";
import ShowWidgetButton from "./ShowWidgetButton.vue";

type ShellWindow = { noisyShell?: { showWidget?: () => void } };

describe("ShowWidgetButton", () => {
  afterEach(() => { delete (window as unknown as ShellWindow).noisyShell; });

  it("asks the desktop shell to show the widget", async () => {
    const showWidget = vi.fn();
    (window as unknown as ShellWindow).noisyShell = { showWidget };
    const w = mount(ShowWidgetButton);
    await w.get("button").trigger("click");

    expect([w.get("button").text(), showWidget.mock.calls.length]).toEqual(["Show widget", 1]);
  });

  it("shows nothing in a browser, where there is no widget to show", () => {
    expect(mount(ShowWidgetButton).find("button").exists()).toBe(false);
  });
});
