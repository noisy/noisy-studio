import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { useTheme } from "../composables/useTheme";
import { INITIAL_STATE, MIGRATED_THEME_ID } from "../theme/store";
import ThemeEditor from "./ThemeEditor.vue";

const theme = useTheme();
const root = document.documentElement;
const block = (wrapper: ReturnType<typeof mount>, legend: string) =>
  wrapper.findAll("fieldset").find((f) => f.get("legend").text() === legend)!;

beforeEach(() => { localStorage.clear(); theme.show(INITIAL_STATE); });
afterEach(() => localStorage.clear());

describe("ThemeEditor", () => {
  it("shows the active values: Classic's graphite, your teal, tinted 16%", () => {
    const wrapper = mount(ThemeEditor);
    const you = block(wrapper, "You");
    expect([
      wrapper.get(".base.on").text(),
      you.get(".swatch.on").attributes("aria-label"),
      you.get(".segment.on").text(),
      you.get("output").text(),
    ]).toEqual(["Graphite", "Teal", "Tinted", "16%"]);
  });

  it("applies a swatch at once, to the page, as a Custom", async () => {
    const wrapper = mount(ThemeEditor);
    await block(wrapper, "The agent").get('[aria-label="Magenta"]').trigger("click");
    expect([theme.isCustom.value, root.style.getPropertyValue("--agent-accent")]).toEqual([true, "#ff6ec7"]);
  });

  it("switches the base to paper and brings both accents along in their darker shades", async () => {
    const wrapper = mount(ThemeEditor);
    await wrapper.findAll(".base").find((b) => b.text() === "Paper (light)")!.trigger("click");
    expect([root.style.colorScheme, theme.active.value.you.accent, block(wrapper, "You").get(".swatch.on").attributes("aria-label")])
      .toEqual(["light", "#00665f", "Teal"]);
  });

  it("refuses a strength that would make your name unreadable: says why and puts the slider back", async () => {
    const wrapper = mount(ThemeEditor);
    const slider = block(wrapper, "You").get<HTMLInputElement>('input[type="range"]');
    await slider.setValue("40");
    expect([slider.element.value, theme.active.value.you.strength, theme.isCustom.value]).toEqual(["16", 16, false]);
    expect(block(wrapper, "You").get('[role="alert"]').text()).toBe("Not applied.Your name on your bubble in the see-through widget would read at 3.14:1; text needs 4.5:1.");
  });

  it("refuses an unreadable colour from the free picker, and the next good one clears the message", async () => {
    theme.select("daylight");
    const wrapper = mount(ThemeEditor);
    const picker = block(wrapper, "You").get<HTMLInputElement>('input[type="color"]');
    await picker.setValue("#9fd8ff");
    expect([picker.element.value, theme.active.value.you.accent, wrapper.find('[role="alert"]').exists()]).toEqual(["#1158b4", "#1158b4", true]);
    await picker.setValue("#7a2a99");
    expect([theme.active.value.you.accent, wrapper.find('[role="alert"]').exists()]).toEqual(["#7a2a99", false]);
  });

  it("greys out the swatches a strong tint would refuse, before they are tried", () => {
    expect(theme.edit({ you: { strength: 22 } }).ok).toBe(true);
    const disabled = block(mount(ThemeEditor), "You").findAll(".swatch[disabled]").map((s) => s.attributes("aria-label"));
    expect(disabled).toEqual(["Blue", "Pink", "Magenta"]);
  });

  it("turns off Strength for a solid bubble", async () => {
    const wrapper = mount(ThemeEditor);
    await block(wrapper, "You").findAll(".segment").find((s) => s.text() === "Solid")!.trigger("click");
    expect([block(wrapper, "You").get('input[type="range"]').attributes("disabled"), block(wrapper, "You").get("output").text()]).toEqual(["", "full"]);
  });

  it("warns, without refusing, about an accent kept from before themes that clashes with a meaning", () => {
    theme.show({ selected: MIGRATED_THEME_ID, draft: null, mine: [{ id: MIGRATED_THEME_ID, name: "My colours", values: { ...theme.active.value, you: { accent: "#e2bd88", bubble: "tint", strength: 8 } } }] });
    const note = mount(ThemeEditor).get('[role="status"]').text();
    expect(note).toContain("Your accent is 0° from the waiting amber");
  });
});
