import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import type { DaemonStatus, Utterance } from "../types";

const calls: string[] = [];
let offline = false;
vi.mock("../api/client", () => ({
  setVoiceMuted: vi.fn(async (muted: boolean) => { calls.push(`voice-muted ${muted}`); }),
  setAgentMuted: vi.fn(async (agent: string, muted: boolean) => { calls.push(`agent-muted ${agent} ${muted}`); }),
  skipUnheard: vi.fn(async (agent?: string) => { calls.push(`skip ${agent}`); return { skipped: 2 }; }),
  speakText: vi.fn(async (_text: string, id: number) => { calls.push(`replay #${id}`); }),
  summarizeUnheard: vi.fn(async (agent?: string) => {
    calls.push(`summarize ${agent}`);
    if (offline) throw new Error("POST /summarize-unheard → HTTP 409");
    return { summarized: 2 };
  }),
}));

import { createIntents } from "./useIntents";
import { useUnheardBacklog } from "./useUnheardBacklog";

function card(id: number, status: string, committedAt: number): Utterance {
  return {
    id, role: "claude", status, text: `message ${id}`, detail: "", cost_usd: 0,
    agent: "alpha", started_at: committedAt, updated_at: committedAt, committed_at: committedAt,
  };
}

const report = vi.fn();
function backlog(mutedAgents: string[], disconnected = false) {
  const status = ref({ muted_agents: mutedAgents } as DaemonStatus);
  const utterances = ref([
    card(2, "unheard — conversation muted", 20),
    card(1, "unheard — conversation muted", 10),
    card(3, "played", 30),
  ]);
  const intents = createIntents(status, ref(disconnected), report, () => {
    status.value = { ...status.value, muted_agents: [] };
    intents.applied([card(4, "unheard", 40)]);
  });
  return useUnheardBacklog(status, utterances, ref("alpha"), intents);
}

beforeEach(() => {
  calls.length = 0;
  offline = false;
});

describe("useUnheardBacklog", () => {
  it("catches up after unmuting, replaying only parked cards oldest first", async () => {
    await backlog(["alpha"]).catchUp();

    expect(calls).toEqual(["voice-muted false", "agent-muted alpha false", "replay #1", "replay #2"]);
  });

  it("skips the backlog first, then unmutes so the next message plays live", async () => {
    await backlog(["alpha"]).skipAll();

    expect(calls).toEqual(["skip alpha", "voice-muted false", "agent-muted alpha false"]);
  });

  it("asks for a summary, then unmutes so the retelling is heard", async () => {
    await backlog(["alpha"]).summarize();

    expect(calls).toEqual(["summarize alpha", "voice-muted false", "agent-muted alpha false"]);
  });

  it("keeps the mutes when an offline session refuses to summarize", async () => {
    offline = true;

    await backlog(["alpha"]).summarize();

    expect(calls).toEqual(["summarize alpha"]);
  });
});

it("uses the code when a played card mentions unheard speech", () => {
  const items = ref([
    { ...card(1, "played — previously unheard", 10), status_coded_text: "played — previously unheard", status_code: "played" },
    { ...card(2, "pending playback", 20), status_coded_text: "pending playback", status_code: "unheard" },
  ]);
  expect(useUnheardBacklog(ref(null), items, ref("alpha"), { run: vi.fn() }).unheard.value.map(u => u.id)).toEqual([2]);
});

it("refuses a disconnected batch before even unmuting", async () => {
  await backlog(["alpha"], true).catchUp();
  expect(calls).toEqual([]);
  expect(report).toHaveBeenCalledWith("command_error", expect.stringContaining("offline"));
});

it("goes on past a card that is already queued or playing", async () => {
  const { speakText } = await import("../api/client");
  vi.mocked(speakText).mockImplementationOnce(async () => {
    calls.push("replay #1 already queued");
    throw Object.assign(new Error("This message is already queued or playing."), { skipped: true });
  });
  report.mockClear();
  expect(await backlog(["alpha"]).catchUp()).toBe(true);
  expect(calls).toEqual(["voice-muted false", "agent-muted alpha false", "replay #1 already queued", "replay #2"]);
  expect(report).not.toHaveBeenCalled();
});

it("stops a batch at a replay the daemon refuses", async () => {
  const { speakText } = await import("../api/client");
  vi.mocked(speakText).mockRejectedValueOnce(new Error("POST /speak → HTTP 500"));
  await backlog(["alpha"]).catchUp();
  expect(calls).toEqual(["voice-muted false", "agent-muted alpha false"]);
  expect(report).toHaveBeenCalledWith("command_error", expect.stringContaining("Catch up"));
});

it("stops a batch when the first unmute fails", async () => {
  const { setVoiceMuted } = await import("../api/client");
  vi.mocked(setVoiceMuted).mockRejectedValueOnce(new Error("Cannot unmute"));
  await backlog(["alpha"]).catchUp();
  expect(calls).toEqual([]);
  expect(report).toHaveBeenCalledWith("command_error", expect.stringContaining("Cannot unmute"));
});
