import { ref, shallowRef } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { DaemonStatus } from "../types";

const calls: [string, boolean][] = [];
let refuse: number | null = null;
vi.mock("../api/client", () => ({
  setAgentPinned: vi.fn(async (agent: string, pinned: boolean) => {
    calls.push([agent, pinned]);
    if (refuse) throw Object.assign(new Error(`POST /pin-agent → HTTP ${refuse}`), { status: refuse });
  }),
}));
import { conversationActions } from "./conversationActions";
import { createIntents } from "./useIntents";

beforeEach(() => { vi.useFakeTimers(); calls.length = 0; refuse = null; });
afterEach(() => vi.useRealTimers());

function setup(patch: Partial<DaemonStatus> = {}) {
  const offline = ref(false);
  const replica = shallowRef({
    agents: { a: 1, b: 2, c: 3 }, active_agent: "a", listening_mode: "pinned", pinned_agents: ["b"], silenced_agents: ["c"], muted_agents: [], ...patch,
  } as unknown as DaemonStatus);
  const report = vi.fn();
  const intents = createIntents(replica, offline, report, vi.fn());
  const snapshot = (next: Partial<DaemonStatus>) => { replica.value = { ...replica.value, ...next }; intents.applied(); };
  const shown = () => [intents.status.value?.pinned_agents, intents.status.value?.silenced_agents, intents.labels.value];
  return { ...conversationActions(intents), intents, offline, report, snapshot, shown };
}

describe("pinning a conversation", () => {
  it("shows the pin at once, pending until the snapshot confirms it", async () => {
    const s = setup();

    const done = s.pinAgent("c");
    await vi.advanceTimersByTimeAsync(1);
    const pending = s.shown();
    s.snapshot({ pinned_agents: ["b", "c"], silenced_agents: [] });

    expect([pending, calls, await done, s.shown()]).toEqual([
      [["b", "c"], [], ["Pin conversation"]], [["c", true]], true, [["b", "c"], [], []]]);
  });

  it("unpins the same way: the conversation waits again", async () => {
    const s = setup();

    const done = s.unpinAgent("b");
    await vi.advanceTimersByTimeAsync(1);
    const pending = s.shown();
    s.snapshot({ pinned_agents: [], silenced_agents: ["b", "c"] });

    expect([pending, calls, await done]).toEqual([[[], ["b", "c"], ["Unpin conversation"]], [["b", false]], true]);
  });

  it("queues a pin while the voice service is away and sends it once on return", async () => {
    const s = setup();
    s.offline.value = true;

    const done = s.pinAgent("c");
    await vi.advanceTimersByTimeAsync(1);
    const queued = [s.shown(), [...calls]];
    s.offline.value = false;
    s.snapshot({});
    await vi.advanceTimersByTimeAsync(1);
    s.snapshot({ pinned_agents: ["b", "c"], silenced_agents: [] });

    expect([queued, calls, await done]).toEqual([[[["b", "c"], [], ["Pin conversation"]], []], [["c", true]], true]);
  });

  it("says storage failed when the daemon could not save the pin", async () => {
    const s = setup();
    refuse = 503;

    const ok = await s.pinAgent("c");

    expect([ok, s.shown()[0], s.intents.failure.value]).toEqual([
      false, ["b"], "Pin conversation · Could not save the pinned conversations. Check storage and retry."]);
  });

  it("takes the preview back and says why when the daemon refuses a muted conversation", async () => {
    const s = setup({ muted_agents: ["c"] });
    refuse = 409;

    const ok = await s.pinAgent("c");

    expect([ok, s.shown(), s.intents.failure.value, s.report.mock.calls]).toEqual([
      false, [["b"], ["c"], []], "Pin conversation · A muted conversation cannot be pinned. Unmute it first.",
      [["command_error", "Pin conversation · A muted conversation cannot be pinned. Unmute it first."]]]);
  });
});
