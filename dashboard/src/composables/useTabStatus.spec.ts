import { effectScope, nextTick, ref } from "vue";
import { afterEach, expect, it, vi } from "vitest";
import type { DaemonStatus } from "../types";
import { useTabStatus } from "./useTabStatus";

afterEach(() => vi.restoreAllMocks());

it.each([false, true])("never puts an active or speaking session path in the browser title (speaking=%s)", (speaking) => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  const key = "/private/example/session-1";
  const status = ref({
    active_agent: key,
    agents_meta: { [key]: { label: key } },
    speaking_agents: speaking ? [key] : [],
  } as unknown as DaemonStatus);
  const scope = effectScope();

  scope.run(() => useTabStatus(status));

  expect(document.title).toBe(speaking
    ? "▶ New conversation — Noisy Studio"
    : "New conversation — Noisy Studio");
  scope.stop();
});

it("follows the turn through a cut even when legacy playback flags linger", async () => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  const status = ref({
    active_agent: "a1", agent_labels: { a1: "Notes", a2: "Review" },
    speaking_agents: ["a1", "a2"], claude_speaking: true,
    turn: { state: "agent_speaking", playback_active: true, owner: "a2" },
  } as unknown as DaemonStatus);
  const scope = effectScope();
  scope.run(() => useTabStatus(status));
  expect(document.title).toBe("▶ Review — Noisy Studio");

  for (const [state, recording, title] of [
    ["handover", false, "Taking the mic — Notes"],
    ["user_speaking", false, "● on air — Notes"],
    ["user_speaking", true, "● recording — Notes"],
    ["muted", true, "muted — Notes"],
    ["idle", false, "Notes — Noisy Studio"],
  ] as const) {
    status.value = { ...status.value, recording, turn: { state, playback_active: false, owner: null } };
    await nextTick();
    expect(document.title).toBe(title);
  }
  scope.stop();
});
