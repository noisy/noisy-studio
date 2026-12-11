import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { useTheme } from "../composables/useTheme";
import { INITIAL_STATE, THEME_STORAGE_KEY } from "../theme/store";
import ThemePicker from "./ThemePicker.vue";

const theme = useTheme();
const names = (wrapper: ReturnType<typeof mount>, group: string) =>
  wrapper.get(`[aria-label="${group}"]`).findAll(".card .name").map((n) => n.text());
const checked = (wrapper: ReturnType<typeof mount>) => wrapper.findAll('[role="radio"][aria-checked="true"]').map((b) => b.get(".name").text());
const button = (wrapper: ReturnType<typeof mount>, text: string) => wrapper.findAll("button").find((b) => b.text() === text)!;

beforeEach(() => { localStorage.clear(); theme.show(INITIAL_STATE); });
afterEach(() => localStorage.clear());

describe("ThemePicker", () => {
  it("lists the built-in themes dark first, then light, Classic chosen, and nothing of yours yet", () => {
    const wrapper = mount(ThemePicker);
    expect([names(wrapper, "Built-in themes"), checked(wrapper), wrapper.find('[aria-label="Your themes"]').exists()])
      .toEqual([[
        "Classic", "Velvet", "Inkwell", "Grove", "Fjord", "Hearth", "Tide", "Signal", "Lift",
        "Porcelain", "Vellum", "Linen", "Daylight",
      ], ["Classic"], false]);
  });

  it("chooses a theme with a click", async () => {
    const wrapper = mount(ThemePicker);
    await wrapper.findAll(".card").find((c) => c.get(".name").text() === "Signal")!.trigger("click");
    expect([theme.selected.value.id, checked(wrapper)]).toEqual(["signal", ["Signal"]]);
  });

  it("shows an edit as a Custom card based on the theme, which stays unchosen, dashed", async () => {
    theme.select("hearth");
    theme.edit({ agent: { strength: 20 } });
    const wrapper = mount(ThemePicker);
    expect([checked(wrapper), wrapper.get(".card.custom .sub").text(), wrapper.get(".card.basis .name").text()])
      .toEqual([["Custom"], "based on Hearth", "Hearth"]);
    expect(wrapper.get('[aria-label="Unsaved Custom theme"]').text()).toContain("choosing another theme discards it");
  });

  it("saves the Custom under a suggested name, then it is yours and chosen", async () => {
    theme.select("tide");
    theme.edit({ you: { strength: 18 } });
    const wrapper = mount(ThemePicker);
    await button(wrapper, "Save as new…").trigger("click");
    expect((wrapper.get("#theme-name").element as HTMLInputElement).value).toBe("My Tide");
    await wrapper.get("form").trigger("submit");
    expect([names(wrapper, "Your themes"), checked(wrapper), theme.isCustom.value]).toEqual([["My Tide"], ["My Tide"], false]);
    expect(JSON.parse(localStorage.getItem(THEME_STORAGE_KEY)!).mine[0].name).toBe("My Tide");
  });

  it("refuses a taken name and says why, keeping the form open", async () => {
    theme.edit({ you: { strength: 22 } });
    const wrapper = mount(ThemePicker);
    await button(wrapper, "Save as new…").trigger("click");
    await wrapper.get("#theme-name").setValue("daylight");
    await wrapper.get("form").trigger("submit");
    expect([wrapper.get('[role="alert"]').text(), theme.isCustom.value]).toEqual(['There is already a theme called "daylight".', true]);
  });

  it("discards the Custom, bringing its theme back", async () => {
    theme.select("lift");
    theme.edit({ agent: { strength: 8 } });
    const wrapper = mount(ThemePicker);
    await button(wrapper, "Discard").trigger("click");
    expect([checked(wrapper), theme.isCustom.value]).toEqual([["Lift"], false]);
  });

  it("saves an edit of a theme of yours back over it", async () => {
    theme.edit({ you: { strength: 20 } });
    theme.saveDraft("Mine");
    theme.edit({ agent: { strength: 11 } });
    const wrapper = mount(ThemePicker);
    await button(wrapper, "Save to “Mine”").trigger("click");
    expect([checked(wrapper), theme.active.value.agent.strength, names(wrapper, "Your themes")]).toEqual([["Mine"], 11, ["Mine"]]);
  });

  it("offers no Save to a built-in theme", () => {
    theme.edit({ you: { strength: 20 } });
    expect(mount(ThemePicker).text()).not.toContain("Save to");
  });

  it("renames and deletes a theme of yours, asking before it deletes", async () => {
    theme.edit({ you: { strength: 20 } });
    theme.saveDraft("Mine");
    const wrapper = mount(ThemePicker);
    await button(wrapper, "Rename").trigger("click");
    await wrapper.get("#theme-name").setValue("Evening");
    await wrapper.get("form").trigger("submit");
    expect(names(wrapper, "Your themes")).toEqual(["Evening"]);
    await button(wrapper, "Delete").trigger("click");
    expect(wrapper.get('[role="alertdialog"]').text()).toContain("Delete “Evening”?");
    await wrapper.get('[role="alertdialog"] .danger').trigger("click");
    expect([wrapper.find('[aria-label="Your themes"]').exists(), checked(wrapper)]).toEqual([false, ["Classic"]]);
  });
});
