import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import type { DaemonStatus, RealtimeSessionReport } from "../types";

const setRealtime = vi.fn(() => Promise.resolve());
const keepRealtime = vi.fn(() => Promise.resolve());
vi.mock("../api/client", () => ({
  setRealtime: (...args: unknown[]) => setRealtime(...(args as [])),
  keepRealtime: (...args: unknown[]) => keepRealtime(...(args as [])),
}));
const { useRealtimeFront: createFront } = await import("./useRealtimeFront");
function useRealtimeFront(status: ReturnType<typeof statusWith>, viewed: import("vue").Ref<string>) {
  return createFront(status, viewed, { run: async intent => {
    expect(intent.policy).toBe("refuse");
    await intent.send(vi.fn());
    return true;
  } });
}

const session = (agent: string, state: "live" | "parked", closing_in: number | null = null): RealtimeSessionReport =>
  ({ agent, state, context_tokens: 4_000, context_limit_tokens: 128_000, minutes: 1, cost_usd: 0.08, closing_in });
const statusWith = (fields: Partial<DaemonStatus>) =>
  ref({ realtime_available: true, realtime_agent: "", realtime_sessions: {}, agent_labels: { a1: "mri", a2: "notes" }, ...fields } as DaemonStatus);

describe("useRealtimeFront", () => {
  it.each([
    { name: "no session", sessions: {}, viewed: "a1", seen: { here: false, parked: false } },
    { name: "the viewed conversation's session hears the mic", sessions: { a1: session("a1", "live") }, viewed: "a1", seen: { here: true, parked: false } },
    { name: "the viewed conversation's session waits parked", sessions: { a1: session("a1", "parked"), a2: session("a2", "live") }, viewed: "a1", seen: { here: true, parked: true } },
  ])("$name", ({ sessions, viewed, seen }) => {
    const front = useRealtimeFront(statusWith({ realtime_sessions: sessions as Record<string, RealtimeSessionReport> }), ref(viewed));

    expect({ here: front.here.value, parked: front.parked.value }).toEqual(seen);
  });

  it("names the parked and the closing sessions for the conversation list", () => {
    const front = useRealtimeFront(statusWith({
      realtime_agent: "a2",
      realtime_sessions: { a1: session("a1", "parked", 30), a2: session("a2", "live") },
    }), ref("a2"));

    expect([front.agent.value, front.parkedAgents.value, front.closingAgents.value]).toEqual(["a2", ["a1"], ["a1"]]);
  });

  it("shows the viewed session's own meter and countdown", () => {
    const front = useRealtimeFront(statusWith({ realtime_sessions: { a1: session("a1", "live", 12) } }), ref("a1"));

    expect([front.meter.value, front.closingIn.value]).toEqual([
      { contextTokens: 4_000, contextLimitTokens: 128_000, minutes: 1, costUsd: 0.08, parts: [] }, 12]);
  });

  it("is not offered by a build that cannot run it", () => {
    expect(useRealtimeFront(statusWith({ realtime_available: false }), ref("a1")).available.value).toBe(false);
  });

  it("starts, ends and keeps open the viewed conversation's session", async () => {
    const front = useRealtimeFront(statusWith({}), ref("a2"));

    await front.start();
    await front.stop();
    await front.keep();

    expect([setRealtime.mock.calls, keepRealtime.mock.calls]).toEqual([[["a2", true], ["a2", false]], [["a2"]]]);
  });
});
