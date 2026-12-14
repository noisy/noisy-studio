import { expect, it } from "vitest";
import { resolveTurn, speakingAgents } from "./turn";
import type { DaemonStatus } from "./types";

it("uses the current owner even if the old speaker has not released playback", () => {
  const status = {
    turn: { state: "agent_speaking", playback_active: true, owner: "a2" }, speaking_agents: ["a1", "a2"],
  } as DaemonStatus;
  expect(speakingAgents(status)).toEqual(["a2"]);
});

it.each([undefined, { state: "future_state", owner: null }])("falls back to legacy flags for %j", (turn) => {
  const status = { turn, ptt_held: true, detection_mode: "auto" } as unknown as DaemonStatus;
  expect(resolveTurn(status).state).toBe("idle");
  expect(resolveTurn({ ...status, detection_mode: "ptt" }).state).toBe("user_speaking");
  expect(resolveTurn({ ...status, recording: true }).state).toBe("user_speaking");
  expect(resolveTurn({ ...status, speaking_agents: ["a1"] })).toEqual({ state: "agent_speaking", playback_active: true, owner: "a1" });
  expect(resolveTurn({ ...status, muted: true, recording: true }).state).toBe("muted");
});
