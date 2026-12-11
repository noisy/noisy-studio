import type { Meta, StoryObj } from "@storybook/vue3";
import { PRESETS } from "../../theme/presets";
import { MARKS } from "./marks";
import ThemeMark from "./ThemeMark.vue";

/** A proposal, not shipped: the app's mark in each built-in theme's
 *  colours, for the day a theme carries its own app icon (like picking an
 *  app icon on Android). Today every theme keeps desktop/build/icon.svg.
 *  What macOS allows at runtime is in README.md beside this file. The dev
 *  build keeps a yellow mark in every theme, so it still marks itself. */
const meta: Meta = { title: "Lab/ThemeLogos", parameters: { layout: "fullscreen" } };
export default meta;

/** The mark at Dock, Finder and menu-bar sizes, on a dark and a light desktop. */
export const Logo: StoryObj = {
  render: () => ({
    components: { ThemeMark },
    setup: () => ({ presets: PRESETS, marks: MARKS, desktops: ["#1d1e22", "#ecebe8"] }),
    template: `<div style="display:grid;gap:0;width:max-content;font:12px var(--sans)">
      <div v-for="bg in desktops" :key="bg" :style="{ background: bg, padding: '24px', display: 'flex', gap: '36px' }">
        <figure v-for="p in presets" :key="p.id" style="margin:0;display:grid;gap:10px;justify-items:start">
          <div v-for="kind in ['app', 'dev']" :key="kind" style="display:flex;align-items:flex-end;gap:10px">
            <ThemeMark :colors="marks[p.id][kind]" :size="96" />
            <ThemeMark :colors="marks[p.id][kind]" :size="32" />
            <ThemeMark :colors="marks[p.id][kind]" :size="16" />
          </div>
          <figcaption :style="{ color: bg === '#ecebe8' ? '#3a3631' : '#b4b8c0' }">{{ p.name }} · app, dev</figcaption>
        </figure>
      </div>
    </div>`,
  }),
};
