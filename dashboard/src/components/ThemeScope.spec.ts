import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import { presetById } from "../theme/presets";
import ThemeScope from "./ThemeScope.vue";

describe("ThemeScope", () => {
  it("puts a built-in theme on its own element: tokens, scheme, page paint and tone", () => {
    const el = mount(ThemeScope, { props: { theme: "daylight" }, slots: { default: "<p>inside</p>" } }).element as HTMLElement;
    expect([el.style.getPropertyValue("--bg0"), el.style.getPropertyValue("--you-ink"), el.style.colorScheme, el.dataset.themeTone, el.textContent])
      .toEqual(["#f3f0e9", "#1f1d1a", "light", "light", "inside"]);
  });

  it("takes any values, a user's Custom included", () => {
    const values = { ...presetById("signal")!.values, agent: { accent: "#4fd0e6", bubble: "solid" as const, strength: 0 } };
    const el = mount(ThemeScope, { props: { theme: values } }).element as HTMLElement;
    expect([el.style.getPropertyValue("--agent-surface"), el.dataset.themeTone]).toEqual(["#4fd0e6", "dark"]);
  });
});
