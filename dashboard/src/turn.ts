import { TURN_STATES, type DaemonStatus, type Turn } from "./types";

function reportedTurn(status: DaemonStatus): Turn | undefined {
  const turn = status.turn;
  return turn && TURN_STATES.includes(turn.state) ? turn : undefined;
}

export function resolveTurn(status: DaemonStatus): Turn {
  const turn = reportedTurn(status);
  if (turn) return turn;

  // Older daemons only publish independent flags.
  if (status.muted) return { state: "muted", owner: null };
  const owner = status.speaking_agents?.[0] ?? null;
  if (owner || status.claude_speaking) return { state: "agent_speaking", owner };
  const held = status.ptt_held && (status.detection_mode === "ptt" || status.dictation?.active);
  if (status.recording || held) return { state: "user_speaking", owner: null };
  return { state: "idle", owner: null };
}

export function speakingAgents(status: DaemonStatus | null): string[] {
  if (!status) return [];
  const turn = reportedTurn(status);
  // A muted microphone does not stop output or hide its captions.
  if (!turn || turn.state === "muted") return status.speaking_agents ?? [];
  return turn.state === "agent_speaking" && turn.owner ? [turn.owner] : [];
}
