import { useAgentActivity } from "./useAgentActivity";
import { ref } from "vue";
import { afterEach, expect, it, vi } from "vitest";
import { voiceMessageStates } from "../storybook/voiceMessageStates";
import { waits } from "../storybook/waitingForUser.fixture";
import type { DaemonStatus } from "../types";
import { useCompanionModel } from "./useCompanionModel";

function companion(snapshot: Partial<DaemonStatus> = {}) {
  const status = ref<DaemonStatus | null>(snapshot as DaemonStatus);
  const viewedAgent = ref<string | null>(null);
  const allUtterances = ref([
    voiceMessageStates.Delivered,
    { ...voiceMessageStates.Delivered, id: 2, agent: "session-2", role: "daemon" as const, status: "played" },
    { ...voiceMessageStates.Delivered, id: 3, agent: null, role: "system" as const },
  ]);
  const model = useCompanionModel({ status, viewedAgent, allUtterances, character: ref(null), offline: ref(false), intents: { run: vi.fn() } });
  return { status, viewedAgent, model };
}

it("shows all conversations without a selection and switches immediately, omitting system annotations", () => {
  const { model, viewedAgent } = companion();
  expect(model.value.feed.map(card => card.id)).toEqual([1, 2]);
  viewedAgent.value = "session-2";
  expect(model.value.feed.map(card => card.id)).toEqual([2]);
  expect(model.value.feed[0].identity?.who).toBe("NOISY STUDIO");
});

it("rebuilds the cards only when the speaker names or colours change, not on every snapshot", () => {
  const speakers = { speaker_labels: { viewer: "Chat · Rowan" }, speaker_colors: { viewer: "purple" } };
  const { model, status } = companion({ ...speakers, agents: { a1: 1 } });
  const feed = model.value.feed;
  status.value = { ...status.value!, speaking_agents: ["a1"] }; // a snapshot about something else
  const afterUnrelated = model.value.feed;
  status.value = { ...status.value!, speaker_labels: { viewer: "Chat · Sam" } };
  expect([afterUnrelated === feed, model.value.feed === feed]).toEqual([true, false]);
});

it("lights only the playback owner, including during a mic mute or handover", () => {
  const { model, status, viewedAgent } = companion({
    agents: { a1: 1, a2: 2 },
    speaking_agents: ["a1", "a2"],
    turn: { state: "agent_speaking", owner: "a2", playback_active: true },
  });
  viewedAgent.value = "a1";
  expect(model.value).toMatchObject({ mode: "idle", playbackActive: false });
  expect(model.value.agents.filter(a => a.speaking).map(a => a.name)).toEqual(["a2"]);
  viewedAgent.value = "a2";
  expect(model.value).toMatchObject({ mode: "claude", playbackActive: true });
  status.value!.turn!.state = "handover";
  expect(model.value).toMatchObject({ mode: "handover", playbackActive: true });
  status.value!.turn!.state = "muted";
  expect(model.value).toMatchObject({ muted: true, playbackActive: true });
});

it("never guesses an owner from legacy global playback", () => {
  const { model, status, viewedAgent } = companion({ claude_speaking: true });
  viewedAgent.value = "a1";
  expect(model.value).toMatchObject({ mode: "idle", playbackActive: false });
  status.value!.speaking_agents = ["a1"];
  expect(model.value).toMatchObject({ mode: "claude", playbackActive: true });
});

it("uses the tab's metadata title and ended flag with a live fallback for legacy heads", () => {
  const { model } = companion({
    agents: { a1: 1, a2: 2 }, agent_labels: { a1: "Notes", a2: "Old" },
    agents_meta: { a2: { label: "Review", online: false, activated_at: 2, offline_since: 10 } },
  });
  expect(model.value.agents).toMatchObject([
    { name: "a1", label: "Notes", online: true }, { name: "a2", label: "Review", online: false },
  ]);
});

afterEach(() => { vi.useRealTimers(); });

it("keeps a long tool run in the tab, log and widget until the daemon ends the turn", () => {
  const running = { text: "Running tests", at: Date.now() / 1000 - 540 };
  const { model, status, viewedAgent } = companion({
    activity: { a1: running, a2: { text: "Old task", at: running.at } },
    agents_meta: { a2: { label: "Review", online: false, activated_at: 2, offline_since: 10 } },
  });
  const { thinking, activityText, activityFor } = useAgentActivity(status);
  viewedAgent.value = "a1";
  expect(thinking.value).toEqual(["a1"]);
  expect(activityText.value).toEqual({ a1: running.text });
  expect(activityFor("a1")).toEqual(running);
  expect(model.value.activity).toBe(running.text);
  status.value!.activity = {};
  expect([thinking.value, activityFor("a1"), model.value.activity]).toEqual([[], null, null]);
});

it("stops counting a turn as working after 600 s without a hook event, as when Esc skips Stop", () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  const started = Date.now() / 1000;
  const { model, status, viewedAgent } = companion({ activity: { a1: { text: "Running tests", at: started } } });
  const { thinking, activityFor } = useAgentActivity(status);
  viewedAgent.value = "a1";
  // The tab's working pulse, the log's activity line and the widget's.
  const surfaces = () => [thinking.value, activityFor("a1")?.text ?? null, model.value.activity];
  const snapshotAfter = (seconds: number) => {
    vi.setSystemTime((started + seconds) * 1000);
    status.value = { ...status.value! }; // the next daemon snapshot, nothing new in it
    return surfaces();
  };
  expect([snapshotAfter(540), snapshotAfter(660)]).toEqual([
    [["a1"], "Running tests", "Running tests"], [[], null, null]]);
  status.value = { ...status.value!, activity: { a1: { text: "Editing", at: Date.now() / 1000 } } };
  expect(surfaces()).toEqual([["a1"], "Editing", "Editing"]);
});

it("in Pinned mode marks the pinned conversations and the mic's as heard, the rest quiet, a hand mute red", () => {
  const { model, status } = companion({
    agents: { a1: 1, a2: 2, a3: 3, a4: 4 }, active_agent: "a1", listening_mode: "pinned", pinned_agents: ["a2", "a4", "gone"],
    silenced_agents: ["a3", "a4"], muted_agents: ["a4"], queued_by_agent: { a3: 2 }, voice_muted: false,
  });
  expect(model.value.agents).toMatchObject([
    { name: "a1", heard: true, quiet: false, pinned: false },
    { name: "a2", heard: true, quiet: false, pinned: true },
    { name: "a3", heard: false, quiet: true, muted: false, waiting: 2 },
    { name: "a4", heard: false, quiet: false, muted: true, pinned: true },
  ]);
  status.value = { ...status.value!, listening_mode: "focus", silenced_agents: ["a2", "a3", "a4"] };
  expect(model.value.agents.map(a => [a.heard, a.pinned])).toEqual([[true, false], [false, true], [false, false], [false, true]]);
  // A real-time session has the speaker: the daemon parks the pinned ones too.
  status.value = { ...status.value!, listening_mode: "pinned", realtime_agent: "a1", silenced_agents: ["a4"] };
  expect(model.value.agents.map(a => a.heard)).toEqual([true, false, false, false]);
});

it("marks the actual Focus recipient, excludes hand mutes and never treats quiet as muted", () => {
  const { model, status, viewedAgent } = companion({
    agents: { a1: 1, a2: 2, a3: 3 }, active_agent: "a1", listening_mode: "focus",
    silenced_agents: ["a2", "a3"], muted_agents: ["a3"], queued_by_agent: { a2: 3 }, voice_muted: false,
  });
  viewedAgent.value = "a3";
  expect(model.value.voiceMuted).toBe(false);
  expect(model.value.agents).toMatchObject([
    { name: "a1", active: false, heard: true, quiet: false, muted: false },
    { name: "a2", heard: false, quiet: true, muted: false, waiting: 3 },
    { name: "a3", active: true, heard: false, quiet: false, muted: true },
  ]);
  status.value!.voice_muted = true;
  expect(model.value.voiceMuted).toBe(true);
  expect(model.value.agents.some(a => a.heard)).toBe(false);
  status.value!.voice_muted = false;
  status.value!.muted_agents = ["a1"];
  expect(model.value.agents[0].heard).toBe(false);
  status.value!.listening_mode = "adhd";
  status.value!.muted_agents = [];
  status.value!.silenced_agents = [];
  expect(model.value.agents.some(a => a.heard || a.quiet || a.muted)).toBe(false);
});

it("an agent stuck on you is not working on any surface, and the widget knows what it asks", () => {
  const { question } = waits();
  const { model, status, viewedAgent } = companion({
    agents: { a1: 1, a2: 2 }, queued_by_agent: {},
    activity: { a1: { text: "AskUserQuestion", at: Date.now() / 1000 } },
    waiting_for_user: { a1: question },
  });
  const { thinking, activityFor } = useAgentActivity(status);
  viewedAgent.value = "a1";

  expect([thinking.value, activityFor("a1"), model.value.activity]).toEqual([[], null, null]);
  expect(model.value.agents).toMatchObject([{ name: "a1", asks: question, working: false }, { name: "a2", asks: null }]);

  status.value = { ...status.value!, waiting_for_user: {} };
  expect([thinking.value, model.value.agents[0].asks]).toEqual([["a1"], null]);
});
