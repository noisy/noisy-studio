import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";
import ConversationRail from "./ConversationRail.vue";
import { RAIL_WIDTH } from "../composables/useColumnWidth";

describe("ConversationRail", () => {
  beforeEach(() => localStorage.clear());

  it("widens when its left edge moves left and remembers the width", async () => {
    const wrapper = mount(ConversationRail, { slots: { default: "<section class='railbox'>Voice</section>" } });
    await wrapper.get("[role=separator]").trigger("keydown", { key: "ArrowLeft" });

    expect([wrapper.get(".rail-shell").attributes("style"), localStorage.getItem(RAIL_WIDTH.storageKey), wrapper.get(".convo-rail").text()])
      .toEqual([expect.stringContaining(`--rail-width: ${RAIL_WIDTH.default + RAIL_WIDTH.step}px`), String(RAIL_WIDTH.default + RAIL_WIDTH.step), "Voice"]);
  });
});
