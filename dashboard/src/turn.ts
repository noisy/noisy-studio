import { TURN_STATES, type DaemonStatus, type Turn } from "./types";

export function reportedTurn(status: DaemonStatus): Turn | undefined {
  const turn = status.turn;
  return turn && TURN_STATES.includes(turn.state) ? turn : undefined;
}

export function resolveTurn(status: DaemonStatus): Turn {
  const turn = reportedTurn(status);
  if (turn) return turn;

  // Older daemons only publish independent flags.
  const owner = status.speaking_agents?.[0] ?? null;
  const playback_active = Boolean(owner || status.claude_speaking);
  if (status.muted) return { state: "muted", playback_active, owner };
  if (playback_active) return { state: "agent_speaking", playback_active, owner };
  const held = status.ptt_held && (status.detection_mode === "ptt" || status.dictation?.active);
  const state = status.recording || held ? "user_speaking" : "idle";
  return { state, playback_active, owner };
}

export function speakingAgents(status: DaemonStatus | null): string[] {
  if (!status) return [];
  const turn = reportedTurn(status);
  if (turn && !turn.playback_active) return [];
  return turn?.owner ? [turn.owner] : status.speaking_agents ?? [];
}
