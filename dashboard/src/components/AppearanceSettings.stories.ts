import type { Meta, StoryObj } from "@storybook/vue3";
import { useTheme } from "../composables/useTheme";
import { THEME_STATES } from "../storybook/theme.fixture";
import type { ThemeState } from "../theme/store";
import AppearanceSettings from "./AppearanceSettings.vue";

/** Settings › Appearance: themes, how to change one, and the live preview
 *  (the app itself wears the theme), then the avatars. Every story here is
 *  live: pick, edit, save - the frame repaints at once. */
const meta: Meta<typeof AppearanceSettings> = {
  title: "Dashboard/AppearanceSettings",
  component: AppearanceSettings,
  parameters: { layout: "fullscreen" },
};
export default meta;
type Story = StoryObj<typeof AppearanceSettings>;

/** Shows a theme state, then optionally clicks through to a moment. */
function story(state: ThemeState, act?: (root: HTMLElement) => void | Promise<void>): Story {
  return {
    render: () => {
      useTheme().show(state);
      return {
        components: { AppearanceSettings },
        template: `<div style="max-width:1000px;padding:20px"><AppearanceSettings /></div>`,
        async mounted() { await act?.(this.$el as HTMLElement); },
      };
    },
  };
}
const click = (root: HTMLElement, text: string) =>
  [...root.querySelectorAll<HTMLButtonElement>("button")].find((b) => b.textContent?.trim() === text)?.click();
const tick = () => new Promise((resolve) => setTimeout(resolve));

/** Nobody chose: the built-in themes, Classic on. */
export const Presets = story(THEME_STATES.presets);

/** One value changed on Hearth (the agent in orchid, 16%): a dashed Custom
 *  card, Hearth dashed as what it is based on, and Save / Discard. */
export const EditedCustom = story(THEME_STATES.custom);

/** Naming the Custom: the field suggests a free name. */
export const SaveFlow = story(THEME_STATES.custom, async (root) => {
  click(root, "Save as new…");
});

/** A taken name is refused, and the form says why. */
export const SaveRefusedName = story(THEME_STATES.custom, async (root) => {
  click(root, "Save as new…");
  await tick();
  const input = root.querySelector<HTMLInputElement>("#theme-name")!;
  input.value = "Daylight";
  input.dispatchEvent(new Event("input"));
  await tick();
  root.querySelector("form")!.requestSubmit();
});

/** Two themes of yours, one chosen: rename and delete under each. */
export const SavedUserTheme = story(THEME_STATES.saved);

/** Deleting asks first. */
export const DeleteConfirm = story(THEME_STATES.saved, async (root) => {
  [...root.querySelectorAll<HTMLButtonElement>(".actions .link")].find((b) => b.textContent === "Delete")?.click();
});

/** A strength that would make your name unreadable is refused: the slider
 *  stays where it was and the note says why. Swatches a strong tint would
 *  refuse are struck through. */
export const RefusedChange = story(THEME_STATES.strongTint, async (root) => {
  const slider = root.querySelector<HTMLInputElement>("#you-strength")!;
  slider.value = "40";
  slider.dispatchEvent(new Event("input"));
});

/** An amber accent kept from the old picker: applied, with a warning that
 *  it reads as "waiting". */
export const MigratedAccent = story(THEME_STATES.migrated);

/** The light theme, on its own paper. */
export const Daylight = story({ selected: "daylight", draft: null, mine: [] });

/** The built-in theme the Theme toolbar picks, chosen here too (or
 *  `&globals=theme:velvet` in the URL): any preset, on its own settings. */
export const ToolbarTheme: Story = {
  render: (_args, { globals }) => story({ selected: String(globals.theme ?? "classic"), draft: null, mine: [] }).render!(_args, { globals } as never),
};
