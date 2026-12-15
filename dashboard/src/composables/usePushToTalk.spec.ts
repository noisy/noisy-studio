import { mount } from "@vue/test-utils";
import { defineComponent, ref } from "vue";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setPtt } from "../api/client";
import type { DaemonStatus } from "../types";
import { usePushToTalk } from "./usePushToTalk";

vi.mock("../api/client", () => ({ setPtt: vi.fn(async () => {}) }));
beforeEach(() => { vi.useFakeTimers(); vi.clearAllMocks(); });
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); });

function mountLease(review = false, overrides: Partial<DaemonStatus> = {}) {
  const status = ref({ detection_mode: "ptt", ...overrides } as DaemonStatus);
  return mount(defineComponent({ setup: () => usePushToTalk(status, ref(review)), render: () => null }));
}

it.each(["blur", "hidden", "unmount"])("releases once and stops renewal on %s", (end) => {
  const wrapper = mountLease();
  wrapper.vm.startPtt();
  wrapper.vm.startPtt();
  vi.advanceTimersByTime(500);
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

it("keeps a Space hold until keyup when visibility changes to visible", () => {
  const wrapper = mountLease();
  window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space" }));
  vi.spyOn(document, "hidden", "get").mockReturnValue(false);
  document.dispatchEvent(new Event("visibilitychange"));
  vi.advanceTimersByTime(500);
  window.dispatchEvent(new KeyboardEvent("keyup", { code: "Space" }));
  expect(vi.mocked(setPtt).mock.calls).toEqual([[true], [true], [false]]);
  wrapper.unmount();
});
