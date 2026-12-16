import type { Meta, StoryObj } from "@storybook/vue3";
import type { Utterance, WaitingForUser } from "../types";
import { waits } from "../storybook/waitingForUser.fixture";
import { conversationTimeline } from "../composables/conversationTimeline";
import ConversationLog from "./ConversationLog.vue";

const meta: Meta<typeof ConversationLog> = {
  component: ConversationLog,
  title: "Dashboard/ConversationLog",
};
export default meta;

const now = Date.now() / 1000;
const feed: Utterance[] = [
  { id: 1, role: "user", status: "delivered to Claude", text: "Sprawdź czy pipeline na branchu feature/auth przeszedł.", detail: "STT 1.1 s · 7.8 s AUDIO", cost_usd: 0.0005, agent: null, started_at: now - 260, updated_at: now - 250, committed_at: now - 260 },
  { id: 2, role: "claude", status: "played", text: "[altair] „Pipeline #48210 passed — 214 tests green.”", detail: "TTS 1.4 s · 11.2 s AUDIO", cost_usd: 0.0038, agent: null, started_at: now - 240, updated_at: now - 230, committed_at: now - 240 },
  { id: 3, role: "user", status: "delivered to Claude", text: "Okej, odpal deploy na staging i daj znać jak skończy.", detail: "STT 0.9 s · 6.4 s AUDIO", cost_usd: 0.0004, agent: null, started_at: now - 120, updated_at: now - 110, committed_at: now - 120 },
  { id: 4, role: "claude", status: "synthesizing (Grok TTS)…", text: "", detail: "QUEUE POS 1", cost_usd: 0, agent: null, started_at: now - 20, updated_at: now - 20, committed_at: now - 20 },
  { id: 5, role: "user", status: "recording…", text: "No dobra, to teraz przejdźmy do refaktoru modułu billing i", detail: "VAD OPEN · 3.2 s", cost_usd: 0, agent: null, started_at: now - 4, updated_at: now, committed_at: now - 4 },
];

export const Feed: StoryObj<typeof ConversationLog> = {
  args: { utterances: feed },
  render: (args) => ({
    components: { ConversationLog },
    setup: () => ({ args }),
    template: `<div style="max-width:760px"><ConversationLog v-bind="args" /></div>`,
  }),
};

export const AgentMetadata: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: {
    utterances: feed.map((row) => ({ ...row, agent_label: "Build assistant" })),
  },
};

// #22: a subagent's speech stays in the parent conversation's feed, but is
// clearly NOT the main agent - own name, own accent. This story is the
// design surface for that decoration.
const subagentFeed: Utterance[] = [
  { id: 1, role: "user", status: "delivered to Claude", text: "Spawn a researcher and summarize the findings aloud.", detail: "STT 0.8 s · 5.2 s AUDIO", cost_usd: 0.0004, agent: null, started_at: now - 200, updated_at: now - 195, committed_at: now - 200 },
  { id: 2, role: "claude", status: "played", voice: "lux", text: "On it - the researcher will report back in a moment.", detail: "TTS 1.2 s · 6.0 s AUDIO", cost_usd: 0.0021, agent: null, started_at: now - 180, updated_at: now - 170, committed_at: now - 180 },
  { id: 3, role: "claude", status: "played", speaker: "researcher", voice: "luna", text: "Findings: three of the five endpoints lack rate limiting - details on screen.", detail: "TTS 1.5 s · 9.4 s AUDIO", cost_usd: 0.0034, agent: null, started_at: now - 120, updated_at: now - 110, committed_at: now - 120 },
  { id: 4, role: "claude", status: "played", voice: "lux", text: "That matches my read - I suggest we fix the auth endpoint first.", detail: "TTS 1.1 s · 7.2 s AUDIO", cost_usd: 0.0025, agent: null, started_at: now - 60, updated_at: now - 50, committed_at: now - 60 },
];

export const WithSubagent: StoryObj<typeof ConversationLog> = {
  args: { utterances: subagentFeed },
  render: (args) => ({
    components: { ConversationLog },
    setup: () => ({ args }),
    template: `<div style="max-width:760px"><ConversationLog v-bind="args" /></div>`,
  }),
};

// Real-time: quick exchanges with the real-time model (narrower,
// lighter, the reply under its own name "REAL-TIME"), a question it forwarded,
// the reasoning model's answer in full weight, and a reply cut short.
const liveFeed: Utterance[] = [
  { id: 1, role: "user", status: "delivered — to real-time", live: true, text: "Jak idą testy modułu realtime?", detail: "", cost_usd: 0, agent: null, started_at: now - 90, updated_at: now - 90, committed_at: now - 90 },
  { id: 2, role: "claude", status: "played — real-time", live: true, speaker: "Real-time", voice: "altair", text: "Pytam reasoning model, chwilka.", detail: "", cost_usd: 0, agent: null, started_at: now - 89, updated_at: now - 89, committed_at: now - 89 },
  { id: 3, role: "user", status: "delivered to Claude", text: "[REAL-TIME MODEL] Krzysztof rozmawia teraz głosowo z real-time modelem… «Jak idą testy modułu realtime?»", detail: "", cost_usd: 0, agent: null, started_at: now - 88, updated_at: now - 80, committed_at: now - 88 },
  { id: 4, role: "claude", status: "played — voiced by real-time", voice: "altair", text: "805 testów przechodzi, jeden pominięty. Moduł działa w demonie.", detail: "", cost_usd: 0, agent: null, started_at: now - 60, updated_at: now - 60, committed_at: now - 60 },
  { id: 5, role: "claude", status: "played — real-time, interrupted", live: true, speaker: "Real-time", voice: "altair", text: "Reasoning model mówi, że wszystkie testy przechodzą i moduł …", detail: "", cost_usd: 0, agent: null, started_at: now - 58, updated_at: now - 55, committed_at: now - 58 },
  { id: 6, role: "user", status: "delivered — to real-time", live: true, text: "Super, to wystarczy.", detail: "", cost_usd: 0, agent: null, started_at: now - 54, updated_at: now - 54, committed_at: now - 54 },
];

export const RealTime: StoryObj<typeof ConversationLog> = {
  args: { utterances: liveFeed },
  render: (args) => ({
    components: { ConversationLog },
    setup: () => ({ args }),
    template: `<div style="max-width:760px"><ConversationLog v-bind="args" /></div>`,
  }),
};

export const InboxDeliveryStates: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: {utterances: [
    ["delivery confirmed", "Receiving agent acknowledged this message; task completion is separate."],
    ["delivery unknown", "No acknowledgement received from Claude. It may have arrived; check the session before resending. No automatic resend. Receipt support requires the updated Noisy Studio MCP tools."],
    ["sent — unconfirmed", "Written to the inbox; the host may hold or refuse it."],
    ["delivery uncertain — not retried", "The connection ended during the write. No automatic resend."],
    ["unavailable — action needed", "Open this Claude conversation and type and send any message—for example, ‘hello’—to reconnect voice delivery. No special command is needed."],
    ["delivery rejected", "The registered endpoint could not be used."],
  ].map(([status, delivery_detail], index) => ({
    ...feed[0]!, id: index + 20, text: "Please check the release changes.",
    status, delivery_detail, agent_label: "Release assistant",
  }))},
};

export const HookDeliveryWithWake: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: {utterances: [
    ["ready — awaiting pickup", "Waiting for the receiving hook; idle sessions can be woken automatically."],
    ["delivered to Release assistant", "Handed to the receiving hook."],
  ].map(([status, delivery_detail], index) => ({
    ...feed[0]!, id: index + 40, text: "Please check the release changes.",
    status, delivery_detail, agent_label: "Release assistant",
  }))},
};

export const ActionNeeded: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: { utterances: [
    "Open this Claude conversation and type and send any message—for example, ‘hello’—to reconnect voice delivery. No special command is needed.",
    "Update the Noisy Studio integration in Claude, then resume this conversation to enable voice delivery.",
    "Resume this conversation in your agent to continue receiving voice messages.",
  ].map((delivery_detail, index) => ({
    ...feed[0]!, id: index + 60, status: "unavailable — action needed", delivery_detail,
    text: "Please check the release changes.",
  })) },
};

/** It waited over a day, so the daemon gave up on it. The words stay in view;
 * ✕ clears the card. */
export const NotDeliveredAfterADay: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: { utterances: [
    { ...feed[0]!, id: 70, text: "Please check the release changes before lunch.", duration_s: 12.4, detail: "12.4s audio · live",
      status: "not delivered — waited over a day",
      delivery_detail: "It waited over a day, so it was not sent. Say it again if you still need it.",
      started_at: now - 90_000, committed_at: now - 90_000 },
    { ...feed[0]!, id: 71, text: "Did you check the release changes?", status: "delivery confirmed" },
  ] },
};

const microphoneHistory: Utterance[] = [
  { ...feed[0]!, id: 80, role: "system", detail: "", agent: "older", text: "MIC → Desk microphone", started_at: now - 120, committed_at: now - 120 },
  { ...feed[0]!, id: 81, role: "system", detail: "", agent: "older", text: "MIC → Headset", started_at: now - 60, committed_at: now - 60 },
  { ...feed[0]!, id: 82, agent: "newer", text: "This is a new conversation.", started_at: now, committed_at: now },
];
export const NewConversationWithoutOldMicRows: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: { utterances: conversationTimeline(microphoneHistory, "newer", now - 30) },
};
export const ExistingConversationWithMicChanges: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: { utterances: conversationTimeline(microphoneHistory, "older", now - 180) },
};

export const BriefMicrophoneFlapping: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: { utterances: [
    { ...microphoneHistory[0]!, text: "MIC → system default (waiting for ‘Headset’)", detail: "×3" },
    { ...microphoneHistory[1]!, detail: "×3" },
  ] },
};

export const TrimmedHistory: StoryObj<typeof ConversationLog> = {
  args: { utterances: feed, historyTrimmed: true },
};
import { voiceMessageStates } from '../storybook/voiceMessageStates';
export const RecordingCard: StoryObj<typeof ConversationLog> = { args: { utterances: [voiceMessageStates.Recording] } };
export const TranscribingCard: StoryObj<typeof ConversationLog> = { args: { utterances: [voiceMessageStates.Transcribing] } };
export const LivePartialCard: StoryObj<typeof ConversationLog> = { args: { utterances: [voiceMessageStates.LivePartial] } };
export const AwaitingAgentCard: StoryObj<typeof ConversationLog> = { args: { utterances: [voiceMessageStates.AwaitingAgent] } };

// A long voice message handed out in parts (#38). Past 170 s the part in
// progress is committed and recording goes on into the next one: the
// committed part waits in the feed as "Part 1 · continues…", the next part
// fills the composer, and once the message is finished its parts stack
// under one header at the last part's place.
import { messagePartStates } from '../storybook/messagePartStates';
export const LongMessagePartInProgress: StoryObj<typeof ConversationLog> = { ...Feed, args: { utterances: messagePartStates.PartInProgress } };
export const LongMessageContinues: StoryObj<typeof ConversationLog> = { ...Feed, args: { utterances: messagePartStates.Continues } };
export const LongMessageFinalPartTranscribing: StoryObj<typeof ConversationLog> = { ...Feed, args: { utterances: messagePartStates.FinalPartTranscribing } };
export const LongMessageStacked: StoryObj<typeof ConversationLog> = { ...Feed, args: { utterances: messagePartStates.Stacked } };
export const LongMessageLastPartScratched: StoryObj<typeof ConversationLog> = { ...Feed, args: { utterances: messagePartStates.LastPartScratched } };

export const GuestAndDaemon: StoryObj<typeof ConversationLog> = {
  ...Feed,
  args: {
    speakerColors: { viewer: "purple" },
    speakerLabels: { viewer: "Chat · Rowan" },
    utterances: [
      { ...feed[1]!, speaker: "viewer", text: "Can we see the result?" },
      { ...feed[3]!, role: "daemon", status: "queued" },
    ],
  },
};

/** The agent is stuck until you act in its own window: the card stands where
 *  its reply would be, in place of the busy line. What you said since waits
 *  below it. */
const waiting = (wait: WaitingForUser): StoryObj<typeof ConversationLog> => ({
  ...Feed,
  args: { utterances: [...feed.slice(0, 3), { ...voiceMessageStates.AwaitingAgent, id: 9, started_at: now - 30, updated_at: now - 30, committed_at: now - 30 }], asks: wait },
});
export const AsksAQuestion = waiting(waits().question);
export const PlanToApprove = waiting(waits().plan);
export const NeedsPermission = waiting(waits().permission);
