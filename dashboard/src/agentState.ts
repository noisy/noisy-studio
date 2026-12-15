import { pinnedAgents } from "./pinned";
import type { DaemonStatus, ListeningMode } from "./types";
import { waitLine, waitTitle } from "./waitingForUser";

/** Who you hear, for the list and the widget. `heard` is the set a mode
 *  picks out: Focus - the mic's conversation (it follows the mic recipient,
 *  even while previewing another one); Pinned - the pinned ones and the
 *  mic's; ADHD marks nobody (you hear everyone). Empty with every agent
 *  muted. While a real-time session has the speaker the daemon parks every
 *  other conversation, pinned or not, so only the mic's stays marked. A hand
 *  mute is taken out per row (agentState). */
export function agentOutput(status: DaemonStatus | null) {
  const listening: ListeningMode = status?.listening_mode ?? "adhd";
  const pinned = pinnedAgents(status);
  const mic = status?.active_agent ? [status.active_agent] : [];
  const audible = status?.realtime_agent ? [] : pinned;
  const picked = listening === "focus" ? mic : listening === "pinned" ? [...audible, ...mic] : [];
  return {
    muted: status?.muted_agents ?? [],
    silenced: status?.silenced_agents ?? [],
    heard: status?.voice_muted ? [] : picked,
    pinned,
    listening,
    queued: status?.queued_by_agent ?? {},
    asks: status?.waiting_for_user ?? {},
  };
}

type Output = ReturnType<typeof agentOutput>;
// The pins and the mode are optional: a caller that knows no Pinned mode
// (a story, an older fixture) reads as ADHD with nothing pinned.
type Signals = Omit<Output, "pinned" | "listening"> & Partial<Pick<Output, "pinned" | "listening">> & {
  speaking: string[];
  thinking: string[];
  live: string;
  parkedLive: string[];
  closingLive: string[];
};

export function agentState(name: string, signals: Signals, online = true, hidden = false) {
  const muted = signals.muted.includes(name);
  return {
    online,
    muted,
    quiet: online && !hidden && !muted && signals.silenced.includes(name),
    heard: online && !hidden && !muted && signals.heard.includes(name),
    pinned: !hidden && !!signals.pinned?.includes(name),
    // Which mode picked the heard set, for the row's note. A caller that
    // sends no mode but marks a row heard means Focus.
    listening: signals.listening ?? "focus",
    speaking: signals.speaking.includes(name),
    working: signals.thinking.includes(name),
    waiting: signals.queued[name] ?? 0,
    asks: online && !hidden ? signals.asks[name] ?? null : null, // stuck until you act in its own window
    live: name === signals.live,
    parked: signals.parkedLive.includes(name),
    closing: signals.closingLive.includes(name),
  };
}

export type AgentState = ReturnType<typeof agentState>;

/** The fixed status slot has room for one indicator. A heard or real-time
 * speaker can still carry the violet working colour. */
export function agentIndicator(agent: Partial<AgentState>) {
  if (agent.muted) return "muted";
  if (agent.live || agent.parked) return "realtime";
  if (agent.speaking) return "speaking";
  if (agent.asks) return "asks";
  if (agent.waiting) return "waiting";
  if (agent.heard) return "heard";
  return agent.working ? "working" : "idle";
}

export function agentStatus(agent: Partial<AgentState>, compact = false) {
  if (agent.online === false) return "Ended";
  switch (agentIndicator(agent)) {
    case "muted": return compact ? "Conversation muted" : "Muted";
    case "realtime": {
      const mode = agent.parked ? "Real-time parked" : compact ? "Real-time" : "In background · real-time answers";
      return mode + (agent.closing ? " · closes soon" : "");
    }
    case "speaking": return "Speaking";
    case "asks": return compact ? waitTitle(agent.asks!) : waitLine(agent.asks!);
    case "waiting": return `${agent.waiting} waiting`;
    default: return agent.working ? "Working" : "Ready";
  }
}

/** What it asks, when the one status slot shows something stronger (a mute,
 *  its own voice): being stuck must never be hidden by it. */
export function askNote(agent: Partial<AgentState>) {
  return agent.asks && agentIndicator(agent) !== "asks" ? waitLine(agent.asks) : "";
}

/** Why a row is heard or left out, for its tooltip. */
export function focusNote(agent: Partial<AgentState>) {
  if (agent.listening === "pinned") {
    if (agent.heard) return agent.pinned ? "Pinned: you hear it" : "Not pinned: heard via the mic";
    return agent.quiet ? "Not pinned: its messages wait" : "";
  }
  return agent.heard ? "Focus: you hear it" : agent.quiet ? "Focus is elsewhere: its messages wait" : "";
}
