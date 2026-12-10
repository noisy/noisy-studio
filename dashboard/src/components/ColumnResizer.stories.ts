import type { Meta, StoryObj } from "@storybook/vue3";
import { ref } from "vue";
import ColumnResizer from "./ColumnResizer.vue";
import { clampColumnWidth, LEFT_COLUMN_WIDTH, RAIL_WIDTH } from "../composables/useColumnWidth";

const meta: Meta<typeof ColumnResizer> = { title: "Dashboard/ColumnResizer", component: ColumnResizer };
export default meta;

/** Drag the edge between the two columns, or focus it and use the arrows. */
export const BetweenColumns: StoryObj<typeof ColumnResizer> = {
  render: () => ({
    components: { ColumnResizer },
    setup() {
      const width = ref<number>(LEFT_COLUMN_WIDTH.default);
      return { width, LEFT_COLUMN_WIDTH, resize: (px: number) => (width.value = clampColumnWidth(px, LEFT_COLUMN_WIDTH)), reset: () => (width.value = LEFT_COLUMN_WIDTH.default) };
    },
    template: `<div style="position:relative; display:grid; grid-template-columns:var(--left-column-width) 1fr; gap:20px; height:320px" :style="{ '--left-column-width': width + 'px' }">
      <ColumnResizer :width="width" :limits="LEFT_COLUMN_WIDTH" label="Resize the conversation list" :style="{ left: width + 2 + 'px' }" @resize="resize" @reset="reset" />
      <div style="background:var(--surface-hover); border-radius:8px; padding:12px">Conversations · {{ width }} px</div>
      <div style="background:var(--surface-hover); border-radius:8px; padding:12px">Conversation</div>
    </div>`,
  }),
};

/** The rail's edge, on the rail's left: dragging left widens it (180-460 px). */
export const RailEdge: StoryObj<typeof ColumnResizer> = {
  render: () => ({
    components: { ColumnResizer },
    setup() {
      const width = ref<number>(RAIL_WIDTH.default);
      return { width, RAIL_WIDTH, resize: (px: number) => (width.value = clampColumnWidth(px, RAIL_WIDTH)), reset: () => (width.value = RAIL_WIDTH.default) };
    },
    template: `<div style="display:flex; gap:24px; height:320px">
      <div style="flex:1; background:var(--surface-hover); border-radius:8px; padding:12px">Conversation log</div>
      <div style="position:relative; flex:none; border-left:1px solid var(--line); padding-left:20px" :style="{ width: width + 'px' }">
        <ColumnResizer :width="width" :limits="RAIL_WIDTH" label="Resize the conversation rail" grows="left" style="left:-8px" @resize="resize" @reset="reset" />
        Rail · {{ width }} px
      </div>
    </div>`,
  }),
};
