import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import PinnedLine from "./PinnedLine.vue";
import type { DaemonStatus } from "../types";

const status = (patch: Partial<DaemonStatus> = {}) => ({
  agents: { a: 1, b: 2, c: 3 }, listening_mode: "pinned", active_agent: "a", pinned_agents: ["b"], muted_agents: [], ...patch,
}) as unknown as DaemonStatus;
const line = (agent: string | null, patch: Partial<DaemonStatus> = {}) => mount(PinnedLine, { props: { status: status(patch), agent } });
const look = (w: ReturnType<typeof line>) => [w.get(".pinline-why").text(), w.findAll("button").map((b) => b.text())];

describe("PinnedLine", () => {
  it("offers Pin on an opened conversation that is not pinned: it is only heard via the mic", async () => {
    const w = line("a");

    await w.get("button.pin").trigger("click");

    expect([look(w), w.emitted("pin")]).toEqual([["Not pinned · heard via the mic", ["Pin"]], [["a"]]]);
  });

  it("offers Unpin on a pinned one", async () => {
    const w = line("b");

    await w.get("button.unpin").trigger("click");

    expect([look(w), w.emitted("unpin")]).toEqual([["Pinned · you hear it wherever the mic is", ["Unpin"]], [["b"]]]);
  });

  it("says a conversation viewed without the mic waits, and a hand-muted one cannot be pinned", () => {
    expect([look(line("c")), look(line("a", { muted_agents: ["a"] })), look(line("b", { muted_agents: ["b"] }))]).toEqual([
      ["Not pinned · its messages wait", ["Pin"]],
      ["Muted by hand · silent in every mode", []],
      ["Muted by hand · silent in every mode", ["Unpin"]],
    ]);
  });

  it("never says you hear it while the daemon is silent: all agents muted, or real-time has the speaker", () => {
    expect([
      look(line("b", { voice_muted: true })), look(line("a", { voice_muted: true })),
      look(line("b", { realtime_agent: "a" })), look(line("b", { realtime_agent: "b" })),
    ]).toEqual([
      ["Pinned · silent while all agents are muted", ["Unpin"]],
      ["Not pinned · silent while all agents are muted", ["Pin"]],
      ["Pinned · silent while real-time has the speaker", ["Unpin"]],
      ["Pinned · you hear it wherever the mic is", ["Unpin"]],
    ]);
  });

  it.each([{ listening_mode: "focus" }, { listening_mode: "adhd" }, { agents: {} }] as Partial<DaemonStatus>[])("is absent outside Pinned mode and without a listed conversation", (patch) => {
    expect(line("a", patch).find(".pinline").exists()).toBe(false);
  });
});
