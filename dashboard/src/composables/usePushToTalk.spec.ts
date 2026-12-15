import { mount } from "@vue/test-utils";
import { defineComponent, ref } from "vue";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setPtt } from "../api/client";
import type { DaemonStatus } from "../types";
import { createIntents } from "./useIntents";
import { usePushToTalk } from "./usePushToTalk";

vi.mock("../api/client", () => ({ setPtt: vi.fn(async () => {}) }));
beforeEach(() => { vi.useFakeTimers(); vi.clearAllMocks(); });
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

const report = vi.fn();
function mountLease(review = false, overrides: Partial<DaemonStatus> = {}, offline = ref(false)) {
  const status = ref({ detection_mode: "ptt", ...overrides } as DaemonStatus);
  return mount(defineComponent({ setup: () => usePushToTalk(status, ref(review), createIntents(status, offline, report, vi.fn())), render: () => null }));
}

it.each(["blur", "hidden", "unmount"])("releases once and stops renewal on %s", async (end) => {
  const wrapper = mountLease();
  wrapper.vm.startPtt();
  wrapper.vm.startPtt();
  await vi.advanceTimersByTimeAsync(500);
  if (end === "blur") window.dispatchEvent(new Event("blur"));
  if (end === "hidden") {
    vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    document.dispatchEvent(new Event("visibilitychange"));
  }
  if (end !== "unmount") {
    window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space", repeat: true }));
    vi.advanceTimersByTime(1500);
  }
  wrapper.unmount();
  vi.advanceTimersByTime(1500);
  expect(vi.mocked(setPtt).mock.calls).toEqual([[true], [true], [false]]);
});

it("leaves Space to task review but accepts its explicit button presses", () => {
  const wrapper = mountLease(true);
  window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space" }));
  expect(setPtt).not.toHaveBeenCalled();
  wrapper.vm.startPtt();
  wrapper.vm.stopPtt();
  wrapper.unmount();
  expect(vi.mocked(setPtt).mock.calls).toEqual([[true], [false]]);
});

it.each([{ muted: true }, { detection_mode: "auto" }] as const)("ignores Space in %j", overrides => {
  const wrapper = mountLease(false, overrides);
  window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space" }));
  wrapper.unmount();
  expect(setPtt).not.toHaveBeenCalled();
});

it.each(["input", "select", "textarea", "div"])("leaves Space to an editable %s", tag => {
  const wrapper = mountLease();
  const field = document.body.appendChild(document.createElement(tag));
  if (tag === "div") Object.defineProperty(field, "isContentEditable", { value: true });
  field.dispatchEvent(new KeyboardEvent("keydown", { code: "Space", bubbles: true }));
  field.remove();
  wrapper.unmount();
  expect(setPtt).not.toHaveBeenCalled();
});

it("keeps a Space hold until keyup when visibility changes to visible", async () => {
  const wrapper = mountLease();
  window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space" }));
  vi.spyOn(document, "hidden", "get").mockReturnValue(false);
  document.dispatchEvent(new Event("visibilitychange"));
  await vi.advanceTimersByTimeAsync(500);
  window.dispatchEvent(new KeyboardEvent("keyup", { code: "Space" }));
  expect(vi.mocked(setPtt).mock.calls).toEqual([[true], [true], [false]]);
  wrapper.unmount();
});

it("never starts or renews an offline press on reconnect", async () => {
  const offline = ref(true);
  const w = mountLease(false, {}, offline);
  w.vm.startPtt();
  offline.value = false;
  await vi.advanceTimersByTimeAsync(1500);
  expect(setPtt).not.toHaveBeenCalled();
  expect(report).toHaveBeenCalledWith("command_error", expect.stringContaining("offline"));
  w.unmount();
});

it("stops a failed renewal and reports it once", async () => {
  vi.mocked(setPtt).mockResolvedValueOnce().mockRejectedValueOnce(new Error("Lost hold"));
  const w = mountLease();
  w.vm.startPtt();
  await vi.advanceTimersByTimeAsync(2500);
  expect(setPtt).toHaveBeenCalledTimes(2);
  expect(report).toHaveBeenCalledOnce();
  w.unmount();
});

it("shows the press as pending, never its renewals", async () => {
  vi.mocked(setPtt).mockImplementation(() => new Promise(resolve => setTimeout(resolve, 100)));
  const status = ref({ detection_mode: "ptt" } as DaemonStatus);
  const intents = createIntents(status, ref(false), report, vi.fn());
  const w = mount(defineComponent({ setup: () => usePushToTalk(status, ref(false), intents), render: () => null }));
  w.vm.startPtt();
  const seen = [[...intents.labels.value]];
  await vi.advanceTimersByTimeAsync(50);
  for (const _ of [1, 2, 3]) { // sample each renewal while its request is in flight
    await vi.advanceTimersByTimeAsync(500);
    seen.push([...intents.labels.value]);
  }

  expect([seen, vi.mocked(setPtt).mock.calls.length]).toEqual([[["Push to talk"], [], [], []], 4]);
  w.unmount();
  vi.mocked(setPtt).mockImplementation(async () => {});
});
