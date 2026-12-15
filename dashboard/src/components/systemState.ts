/** Big system-state readout logic for StatusStrip. */

import { reportedTurn, resolveTurn } from "../turn";
import type { DaemonStatus } from "../types";

export interface SystemState {
  label: string;
  detail: string;
  tone: "ok" | "warn" | "off";
}

export function stateLabel(status: DaemonStatus | null, offline: boolean): SystemState {
  if (offline || !status) {
    return { label: "OFFLINE", detail: "DAEMON NOT RESPONDING", tone: "off" };
  }
  const turn = resolveTurn(status);
  if (turn.state === "muted") {
    return { label: "MUTED", detail: "MIC IGNORED — MUTED BY YOU", tone: "warn" };
  }
  if (turn.state === "handover") {
    return { label: "HANDOVER", detail: "TAKING THE MIC", tone: "warn" };
  }
  if (turn.state === "agent_speaking" || (!reportedTurn(status) && !status.listening)) {
    return { label: "SPEAKING", detail: "PLAYBACK ACTIVE", tone: "warn" };
  }
  if (turn.state === "user_speaking") {
    return status.recording
      ? { label: "RECORDING", detail: "CAPTURING YOUR UTTERANCE", tone: "ok" }
      : { label: "ON AIR", detail: "MIC OPEN", tone: "ok" };
  }
  if (!status.listening && status.claude_speaking) {
    return { label: "IDLE", detail: "WAITING FOR ECHO TO FADE", tone: "ok" };
  }
  if (!status.listening) return { label: "PAUSED", detail: "MIC PAUSED", tone: "warn" };
  if (status.realtime_agent) return { label: "LISTENING", detail: "REAL-TIME MIC OPEN", tone: "ok" };
  if (status.detection_mode === "ptt") return { label: "READY", detail: "HOLD TO TALK", tone: "ok" };
  return { label: "LISTENING", detail: `VAD ARMED · QUEUE ${status.queued}`, tone: "ok" };
}
