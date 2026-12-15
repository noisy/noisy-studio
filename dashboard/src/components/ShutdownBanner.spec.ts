import { mount } from "@vue/test-utils";
import { expect, it } from "vitest";
import ShutdownBanner from "./ShutdownBanner.vue";

it("unlocks the controls again after a refused restart", async () => {
  const w = mount(ShutdownBanner, { props: { label: "18s" } });
  await w.get("button").trigger("click");
  expect(w.emitted("restartNow")).toHaveLength(1);
  await w.setProps({ pending: true });
  expect(w.findAll("button:disabled")).toHaveLength(3);
  await w.setProps({ pending: false });
  await w.get(".cancel").trigger("click");
  expect(w.emitted("cancel")).toHaveLength(1);
});

it("says RESTARTING and locks every control until the daemon goes away", async () => {
  const w = mount(ShutdownBanner, { props: { label: "0s", restarting: true } });
  expect([w.get(".restart-now").text(), w.findAll("button:disabled").length]).toEqual(["RESTARTING...", 3]);
  await w.setProps({ restarting: false });
  expect([w.get(".restart-now").text(), w.findAll("button:disabled").length]).toEqual(["restart now", 0]);
});
