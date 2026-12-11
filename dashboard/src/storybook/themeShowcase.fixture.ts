/** Dashboard/ThemeShowcase: one realistic moment, rendered under every
 *  built-in theme so they compare like for like. The conversation list reuses the AgentTabs
 *  fixture and adds what colour has to carry: a muted conversation with
 *  unheard messages (red count), one muted with none (red speaker), waiting
 *  counts and minutes (amber), one row speaking (green), three working
 *  (violet). Folds and the repository style are pinned: left out, AgentTabs
 *  reads the viewer's remembered ones and the board would differ per browser. */
import { NOW, projectArgs } from "./agentTabs.fixture";
import type { Character, DaemonStatus, Utterance } from "../types";

export const LIST_ARGS = {
  ...projectArgs(false),
  queued: { bucky: 2, release: 1, mobile: 3 },
  muted: ["mobile", "diet"],
  foldedProjects: [] as string[],
  repoListStyle: "hover" as const,
};

/** The overview's excerpt: six rows, one of each signal. */
const MINI_IDS = ["dash", "bucky", "qa", "bugs", "mobile", "diet"];
const pick = <T>(record: Record<string, T>) => Object.fromEntries(Object.entries(record).filter(([id]) => MINI_IDS.includes(id)));
export const MINI_LIST_ARGS = {
  ...LIST_ARGS,
  agents: pick(LIST_ARGS.agents),
  meta: pick(LIST_ARGS.meta),
  thinking: ["bugs"],
  activity: { bugs: "Bash · pytest" },
  queued: { bucky: 2, mobile: 3 },
  settledAgents: null,
};

const at = (secondsAgo: number) => NOW - secondsAgo;
const row = (id: number, fields: Partial<Utterance>): Utterance => ({
  id, role: "claude", status: "played", text: "", detail: "", cost_usd: 0, agent: "dash",
  agent_label: "noisy-studio · dashboard", started_at: at(600 - id * 60), updated_at: at(600 - id * 60),
  committed_at: at(600 - id * 60), ...fields,
});

export const FEED: Utterance[] = [
  row(1, { role: "user", status: "delivered", text: "The app looks serious, but sad. Can I have themes, and change them?", detail: "STT 0.9 s · 5.1 s AUDIO", cost_usd: 0.0004 }),
  row(2, { voice: "lux", text: "Built-in ones to start from. Change any value and it becomes **your** Custom theme, kept under a name.", detail: "TTS 1.2 s · 7.4 s AUDIO", cost_usd: 0.0031 }),
  row(3, { role: "user", status: "delivered", text: "And keep waiting amber, whatever accent I pick.", detail: "STT 0.7 s · 3.2 s AUDIO", cost_usd: 0.0003 }),
  row(4, { voice: "lux", status: "playing", text: "Meaning colours are fixed in every theme: amber waits, red mutes, green speaks, violet thinks. The accent only paints taste.", detail: "TTS 1.4 s · 9.8 s AUDIO", cost_usd: 0.0042 }),
  row(5, { role: "user", status: "recording…", text: "Show me the bold one first, then", detail: "VAD OPEN · 2.4 s", started_at: NOW - 3, updated_at: NOW, committed_at: NOW - 3 }),
];

/** The overview's excerpt: one bubble each, plus a short follow-up. */
export const MINI_FEED: Utterance[] = [FEED[0], FEED[1]];

export const RAIL_STATUS = {
  detection_mode: "auto", end_silence_ms: 4000, input_device: "Jabra Link 380", language: "en", mic_sensitivity: 50,
  smart_turn: 0, tts_mode: "batch", mode: "live", max_utterance_ms: 600000, realtime_idle_minutes: 10, realtime_delivery: "off",
  muted: false, voice_muted: false, listening_mode: "adhd", ptt_held: false, realtime_agent: "",
  hotkeys: { configured: true, permission: "granted", armed: true, bindings: { toggle: "F15" }, stored: { toggle: "F15" } },
} as unknown as DaemonStatus;

export const DEVICES = [{ name: "Jabra Link 380", default: true }, { name: "MacBook Pro Microphone", default: false }];

export const CHARACTER: Character = { voice: "lux", speed: 1, humor: 20, honesty: 60, verbosity: 40, talkative: 40 } as Character;

export const REALTIME_METER = { contextTokens: 23_400, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 };
