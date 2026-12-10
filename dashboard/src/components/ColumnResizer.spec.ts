import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import ColumnResizer from "./ColumnResizer.vue";
import { LEFT_COLUMN_WIDTH, RAIL_WIDTH } from "../composables/useColumnWidth";

async function pressArrowsThenReset(props: InstanceType<typeof ColumnResizer>["$props"]) {
  const wrapper = mount(ColumnResizer, { props });
  const handle = wrapper.get("[role=separator]");
  await handle.trigger("keydown", { key: "ArrowRight" });
  await handle.trigger("keydown", { key: "ArrowLeft" });
  await handle.trigger("keydown", { key: "Enter" });
  await handle.trigger("dblclick");
  return [wrapper.emitted("resize"), wrapper.emitted("reset")?.length];
}

describe("ColumnResizer", () => {
  it("resizes by keyboard steps and resets on double-click", async () => {
    expect(await pressArrowsThenReset({ width: 300, limits: LEFT_COLUMN_WIDTH, label: "Resize the conversation list" }))
      .toEqual([[[316], [284]], 1]);
  });

  it("widens a column that grows left when its edge moves left", async () => {
    expect(await pressArrowsThenReset({ width: 260, limits: RAIL_WIDTH, label: "Resize the conversation rail", grows: "left" }))
      .toEqual([[[244], [276]], 1]);
  });
});
