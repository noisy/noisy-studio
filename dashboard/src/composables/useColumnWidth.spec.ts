import { beforeEach, describe, expect, it } from "vitest";
import { clampColumnWidth, LEFT_COLUMN_WIDTH, RAIL_WIDTH, useColumnWidth } from "./useColumnWidth";

describe("useColumnWidth", () => {
  beforeEach(() => localStorage.clear());

  it("clamps to the column's limits", () => {
    expect([clampColumnWidth(10, LEFT_COLUMN_WIDTH), clampColumnWidth(300.4, LEFT_COLUMN_WIDTH), clampColumnWidth(5000, RAIL_WIDTH)])
      .toEqual([LEFT_COLUMN_WIDTH.min, 300, RAIL_WIDTH.max]);
  });

  it("remembers the width per browser and resets to the default", () => {
    useColumnWidth(LEFT_COLUMN_WIDTH).set(400);
    const reopened = useColumnWidth(LEFT_COLUMN_WIDTH);
    const remembered = reopened.width.value;
    reopened.reset();

    expect([remembered, useColumnWidth(LEFT_COLUMN_WIDTH).width.value]).toEqual([400, LEFT_COLUMN_WIDTH.default]);
  });

  it("remembers each column on its own", () => {
    useColumnWidth(RAIL_WIDTH).set(340);

    expect([useColumnWidth(LEFT_COLUMN_WIDTH).width.value, useColumnWidth(RAIL_WIDTH).width.value]).toEqual([LEFT_COLUMN_WIDTH.default, 340]);
  });
});
