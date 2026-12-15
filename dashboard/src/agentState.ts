import type { DaemonStatus } from "./types";
import { waitLine, waitTitle } from "./waitingForUser";

/** Focus follows the mic recipient, even while previewing another conversation. */
export function agentOutput(status: DaemonStatus | null) {
  return {
    muted: status?.muted_agents ?? [],
    silenced: status?.silenced_agents ?? [],
    heard: status?.listening_mode === "focus" && !status.voice_muted ? status.active_agent : null,
    queued: status?.queued_by_agent ?? {},
    asks: status?.waiting_for_user ?? {},
  };
}

type Signals = ReturnType<typeof agentOutput> & {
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
    heard: online && !hidden && !muted && name === signals.heard,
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

export function focusNote(agent: Partial<AgentState>) {
  return agent.heard ? "Focus: you hear it" : agent.quiet ? "Focus is elsewhere: its messages wait" : "";
}
