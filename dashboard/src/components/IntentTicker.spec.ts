import { mount } from "@vue/test-utils";
import { expect, it } from "vitest";
import IntentTicker from "./IntentTicker.vue";

it("keeps queued changes visible alongside a refusal and clears on confirmation", async () => {
  const w = mount(IntentTicker, { props: { labels: ["Tab order"], offline: true, failure: "Replay refused" } });
  expect(w.get('[role="status"]').text()).toContain("Queued");
  expect(w.get('[role="alert"]').text()).toContain("Replay refused");
  await w.get("button").trigger("click");
  expect(w.emitted("dismiss")).toHaveLength(1);
  await w.setProps({ offline: false, failure: "" });
  expect(w.text()).toContain("Pending");
  await w.setProps({ labels: [] });
  expect(w.text()).toBe("");
});
