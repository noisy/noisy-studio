import { useTheme } from "../src/composables/useTheme";
import { DEFAULT_PRESET, PRESETS, presetById } from "../src/theme/presets";
import type { Preview } from "@storybook/vue3";
import "../src/styles/hud.css";
import "./preview.css";

// Every story wears a built-in theme, Classic unless the Theme toolbar (or a
// story's own `globals: { theme }`) says otherwise. Shown, never stored: the
// Storybook origin's localStorage keeps no theme of its own.
const preview: Preview = {
  initialGlobals: { theme: DEFAULT_PRESET },
  globalTypes: {
    theme: { description: 'Built-in theme', toolbar: {
      title: 'Theme', icon: 'paintbrush', dynamicTitle: true,
      items: PRESETS.map((p) => ({ value: p.id, title: p.name })),
    } },
  },
  decorators: [(story, context) => {
    const selected = presetById(String(context.globals.theme))?.id ?? DEFAULT_PRESET;
    useTheme().show({ selected, draft: null, mine: [] });
    return { components: { story }, template: '<story />' };
  }],
  parameters: {
    backgrounds: { disable: true },
    options: { storySort: { order: ['Product', 'Companion', 'HUD', 'Synthetic Screenshots'] } },
  },
};

export default preview;
