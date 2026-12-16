/** Typed client for the listener daemon — the app's only fetch site.
 *
 * All URLs are relative: same-origin when the daemon serves the built app
 * at /next, proxied by Vite in development (see vite.config.ts).
 */

import type { Character, ConversationHotkeyResult, DaemonStatus, DictationState, InputDevice, ListeningMode, SettingsPatch, Utterance, HotkeyState } from "../types";
import { canonicalCharacter } from "../character";

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`GET ${path} → HTTP ${response.status}`);
  return response.json() as Promise<T>;
}

async function post(path: string, body: object): Promise<void> {
  const response = await fetch(path, { method: "POST", body: JSON.stringify(body) });
  if (!response.ok) {
    throw Object.assign(new Error(`POST ${path} → HTTP ${response.status}`), { status: response.status });
  }
}

async function postJson<T>(path: string, body: object, signal?: AbortSignal): Promise<T> {
  const init = { method: "POST", body: JSON.stringify(body) };
  const response = await fetch(path, signal ? { ...init, signal } : init);
  if (!response.ok) throw Object.assign(new Error(`POST ${path} → HTTP ${response.status}`), { status: response.status });
  return response.json() as Promise<T>;
}

export function getStatus(): Promise<DaemonStatus> {
  return getJson<DaemonStatus>("/status");
}

export interface DaemonEvent {
  seq: number;
  ts: number;
  kind: string;
  detail: string;
}

export async function getEvents(sinceSeq: number): Promise<DaemonEvent[]> {
  const body = await getJson<{ events: DaemonEvent[] }>(`/events?since=${sinceSeq}`);
  return body.events;
}

/** A failure only this window saw, for the daemon's warnings trail. */
export function reportWarning(kind: string, detail: string): Promise<void> {
  return post("/warnings", { kind, detail });
}

export async function getUtterances(agent?: string): Promise<Utterance[]> {
  const query = agent ? `?agent=${encodeURIComponent(agent)}` : "";
  const body = await getJson<{ utterances: Utterance[] }>(`/utterances${query}`);
  return body.utterances;
}

export async function getCharacter(agent?: string): Promise<Character> {
  const query = agent ? `?agent=${encodeURIComponent(agent)}` : "";
  const body = await getJson<{ character: Character }>(`/character${query}`);
  return canonicalCharacter(body.character);
}

export function setMuted(muted: boolean): Promise<void> {
  return post("/mute", { muted });
}

/** Speaker-side mute: Claude's speech parks silently as UNHEARD cards. */
export function setVoiceMuted(muted: boolean): Promise<void> {
  return post("/voice-mute", { muted });
}

/** One xAI call site's live verdict — rendered separately from the rest,
 * so a flaky voice endpoint can't masquerade as a bad key. */
export interface EndpointCheck {
  ok?: boolean;
  ms?: number;
  detail?: string;
  /** Still running — the daemon reports verdicts as they land. */
  pending?: boolean;
}
export type DiagnosticChecks = Record<string, EndpointCheck>;

/** Verify-then-commit: live-checks every xAI call site with the candidate
 * key. A key failing its own check is rejected server-side (ok: false) —
 * the checks come back either way so the form can show WHY. */
export async function saveApiKey(
  key: string,
): Promise<{ ok: boolean; checks?: DiagnosticChecks; error?: string }> {
  const response = await fetch("/credentials", {
    method: "POST",
    body: JSON.stringify({ xai_api_key: key }),
  });
  const body = await response.json().catch(() => ({}));
  return { ok: response.ok, ...body };
}

/** The same per-endpoint checks, on demand (SETTINGS → RUN CHECKS). */
export async function runDiagnostics(): Promise<DiagnosticChecks> {
  const body = await getJson<{ checks: DiagnosticChecks }>("/diagnose");
  return body.checks;
}

export function setMode(mode: "batch" | "live"): Promise<void> {
  return post("/mode", { mode });
}

export function setSettings(patch: SettingsPatch): Promise<SettingsPatch & { hotkey_problems?: HotkeyState["problems"] }> {
  return postJson("/settings", patch);
}

export async function getDevices(): Promise<InputDevice[]> {
  const body = await getJson<{ devices: InputDevice[] }>("/devices");
  return body.devices;
}

/** A switch the daemon has not answered by then counts as failed. The
 *  dashboard sends switches one at a time, so a request that never settled
 *  would hold every later click back, with no error shown. */
export const SWITCH_TIMEOUT_MS = 5_000;

function timeoutSignal(ms: number): AbortSignal {
  const controller = new AbortController();
  setTimeout(() => controller.abort(new DOMException("no answer", "TimeoutError")), ms);
  return controller.signal;
}

/** Returns the agent the daemon ACTUALLY made active, which is not always
 *  the one asked for - the caller must reconcile against it rather than
 *  assume the request won. */
export async function setActiveAgent(name: string): Promise<string | null> {
  const body = await postJson<{ active_agent: string | null }>(
    "/active-agent", { name }, timeoutSignal(SWITCH_TIMEOUT_MS),
  );
  return body.active_agent ?? null;
}

/** Give a conversation its own global talk key ("" or null clears it).
 *  Read `problem` and `moved_from` from the result: a refused chord keeps
 *  the old key, a chord another conversation owned moves here. */
export function setConversationHotkey(conversation: string, chord: string | null): Promise<ConversationHotkeyResult> {
  return postJson<ConversationHotkeyResult>("/conversation-hotkey", { conversation, chord });
}

export function dismissAgent(name: string): Promise<void> {
  return post("/dismiss-agent", { name });
}

/** Bring a settled conversation back to its project. */
export function restoreAgent(name: string): Promise<void> {
  return post("/restore-agent", { name });
}

/** Settle a conversation until `until` (epoch s); null cancels the snooze. */
export function snoozeAgent(name: string, until: number | null): Promise<void> {
  return post("/snooze-agent", { name, until });
}

export function reorderAgents(order: string[]): Promise<void> {
  return post("/reorder-agents", { order });
}

export function setAgentMuted(agent: string, muted: boolean): Promise<void> {
  return post("/mute-agent", { agent, muted });
}

/** Pin a conversation: heard in Pinned mode, beside the mic's. Idempotent. */
export function setAgentPinned(agent: string, pinned: boolean, before?: string | null): Promise<void> {
  return post("/pin-agent", before === undefined ? { agent, pinned } : { agent, pinned, before });
}

/** Focus: hear only the conversation you talk to. Pinned: the pinned ones
 *  and the mic's. ADHD: hear everyone. */
export function setListeningMode(mode: ListeningMode): Promise<void> {
  return post("/listening-mode", { mode });
}

/** Start (or wake) a conversation's live session - it takes the mic - or end it. */
export function setRealtime(agent: string, on: boolean): Promise<void> {
  return post("/realtime", { agent, on });
}

/** Take a brief back out of the conversation's real-time context (and its next sessions'). */
export async function forgetRealtimeContext(agent: string, id: string): Promise<void> {
  const result = await postJson<{ forgotten: boolean }>("/realtime/context/forget", { agent, id });
  if (!result.forgotten) throw new Error("The brief could not be removed.");
}

/** "Keep open": an unused live session about to close starts its time over. */
export function keepRealtime(agent: string): Promise<void> {
  return post("/realtime/keep", { agent });
}

export async function setCharacter(patch: Partial<Character> & { agent?: string }): Promise<Character> {
  const body = await postJson<{ character: Character }>("/character", patch);
  return canonicalCharacter(body.character);
}

/** Renew (held=true) or release (held=false) the push-to-talk lease. */
export async function setPtt(held: boolean): Promise<void> {
  const result = await postJson<{ held: boolean }>("/ptt", { held });
  if (result.held !== held) throw new Error("The microphone hold changed. Try again.");
}

/** Transport pause for SYSTEM-speaker playback: freezes the daemon's
 * player in place (SIGSTOP) and reports the new state. */
export function togglePlaybackPause(): Promise<{ paused: boolean }> {
  return postJson<{ paused: boolean }>("/playback-pause", {});
}

/** Graceful shutdown (#35): schedule (default 5 min), or 0 = right now. */
export function scheduleShutdown(delaySeconds = 300): Promise<{ shutdown_at: number }> {
  return postJson<{ shutdown_at: number }>("/shutdown", { delay_seconds: delaySeconds });
}

export function postponeShutdown(seconds = 60): Promise<{ shutdown_at: number }> {
  return postJson("/shutdown-postpone", { seconds });
}

export function cancelShutdown(): Promise<void> {
  return post("/shutdown-cancel", {});
}

/** Skip the rest of whatever is on the speakers; queued speech continues. */
export function interruptPlayback(): Promise<void> {
  return post("/interrupt", {});
}

/** Skip-all: settle every parked UNHEARD card of the conversation without
 * playing it. Returns how many cards were dismissed. */
export function skipUnheard(agent?: string): Promise<{ skipped: number }> {
  return postJson<{ skipped: number }>("/skip-unheard", agent ? { agent } : {});
}

/** Summarize: settle the conversation's unheard cards and ask its agent to
 * retell them as ONE squashed message. Rejects when the session is offline
 * (nobody could answer, so the cards stay unheard). */
export function summarizeUnheard(agent?: string): Promise<{ summarized: number }> {
  return postJson<{ summarized: number }>("/summarize-unheard", agent ? { agent } : {});
}

/** Typed text, delivered to a conversation as if the user had said it there. */
export function sendConversationMessage(agent: string, text: string): Promise<{ utterance_id: number }> {
  return postJson<{ utterance_id: number }>("/conversation-message", { agent, text });
}

/** Recall a transcript that still waits in the queue (AWAITING CLAUDE). */
export async function cancelTranscript(utteranceId: number): Promise<void> {
  const result = await postJson<{ cancelled: boolean }>("/cancel", { utterance_id: utteranceId });
  if (!result.cancelled) throw new Error("This transcript can no longer be recalled.");
}

/** Replay a spoken message: no new card in the log, the user's click
 * outranks whatever is playing, and source_id ties the playback back to
 * the original bubble (so it can offer STOP while playing). */
export async function speakText(
  text: string,
  sourceId: number,
  agent?: string,
  options?: { interrupt?: boolean },
): Promise<void> {
  const result = await postJson<{ skipped?: boolean }>("/speak", {
    text,
    wait: false,
    card: false,
    // A single replay outranks whatever is playing; batch replays
    // (catch-up) must NOT — interrupting would scramble their order.
    interrupt: options?.interrupt ?? true,
    source_id: sourceId,
    ...(agent ? { agent } : {}),
  });
  // Marked, so a batch can count the message as on its way and go on.
  if (result.skipped) throw Object.assign(new Error("This message is already queued or playing."), { skipped: true });
}

/** Voice-provider switching (issues #36/#37): the catalog describes every
 * engine's setup needs as data, so a new provider never means new UI code. */
export interface ProviderField {
  key: string;
  kind: "secret" | "choice" | "text";
  label: string;
  required: boolean;
  hint?: string;
  options?: string[];
  value?: string;
}

export interface ProviderEntry {
  name: string;
  kind: "cloud-api" | "local";
  label: string;
  directions: ("tts" | "stt")[];
  streaming: { tts: boolean; stt: boolean };
  ready: boolean;
  /** When not ready: why, and how to fix it (rendered inline). */
  ready_detail?: string;
  fields: ProviderField[];
}

export interface ModelDownload {
  name: string;
  label: string;
  state: "missing" | "downloading" | "done" | "error";
  done_bytes: number;
  total_bytes: number;
  detail: string;
}

export interface ProvidersInfo {
  catalog: ProviderEntry[];
  active: { tts: string; stt: string };
  downloads?: ModelDownload[];
}

export function getProviders(): Promise<ProvidersInfo> {
  return getJson<ProvidersInfo>("/providers");
}

/** Switch engines and/or store provider options — active immediately,
 * the daemon re-reads the selection on every call. */
export function setProviders(patch: {
  tts?: string;
  stt?: string;
  local?: Record<string, string>;
  /** Re-kick the model downloads (the RETRY after a failed fetch). */
  prefetch?: boolean;
}): Promise<{ tts: string; stt: string }> {
  return postJson<{ tts: string; stt: string }>("/providers", patch);
}

/** Ask macOS for Input Monitoring now (the settings GRANT button, #97). */
export function requestHotkeyPermission(): Promise<HotkeyState> {
  return postJson<HotkeyState>("/hotkeys/permission", {});
}

/** Ask macOS for Accessibility now (dictation's GRANT button). */
export function requestDictationPermission(): Promise<DictationState> {
  return postJson<DictationState>("/dictation/permission", {});
}

export interface SpeechEngine {
  id: string; provider: string; direction: 'stt' | 'tts'; label: string;
  location: string; model: string; live: boolean; description: string; languages: string;
  state: 'ready' | 'setup' | 'download' | 'downloading' | 'error' | 'unsupported'; detail: string;
  setup_action?: 'system-settings';
  voices: {id: string; label: string}[]; bindings: Record<string, string>;
}
export interface SpeechSettingsInfo {
  revision: string; active: {stt: string; tts: string}; current_voice_labels?: Record<string, string>; engines: SpeechEngine[]; downloads: ModelDownload[];
}
export interface SpeechSettingsPatch {
  operation: 'prepare' | 'apply'; choice: string; revision: string; bindings: Record<string, string>;
}
async function speechRequest<T>(path: string, body?: object): Promise<T> {
  const response = await fetch(path, body === undefined ? undefined : {method:'POST', body:JSON.stringify(body)});
  const payload = await response.json().catch(() => null);
  if (!response.ok) throw Object.assign(new Error(typeof payload?.error === 'string' ? payload.error : 'Could not reach speech settings. Check the connection and retry.'), {recovery:payload?.recovery});
  return payload as T;
}
export function getSpeechSettings(): Promise<SpeechSettingsInfo> { return speechRequest('/speech-settings'); }
export function updateSpeechSettings(patch: SpeechSettingsPatch): Promise<SpeechSettingsInfo> { return speechRequest('/speech-settings', patch); }
export function previewSpeechVoice(choice: string, voice: string): Promise<{audio: string; content_type: string}> {
  return speechRequest('/speech-settings/preview', {choice, voice});
}
export function previewRecognition(choice: string, audio: string): Promise<{text: string; elapsed_ms: number}> {
  return speechRequest('/speech-settings/transcribe', {choice, audio});
}

export function restoreSpeechSettings(revision: string): Promise<SpeechSettingsInfo> {
  return speechRequest('/speech-settings', {operation:'restore-backup', revision});
}

export async function getTaskProgress(signal?: AbortSignal): Promise<import('../components/task-progress/types').TaskSnapshot> {
  const response = await fetch('/tasks', {signal});
  if (!response.ok) throw new Error('Task progress is unavailable');
  const body = await response.json();
  if (!body || typeof body.threads !== 'object' || body.threads === null) throw new Error('Task reporting is not supported by this daemon');
  return body;
}
export async function reviewTask(agent:string, task_id:string, revision:number, action:'opened'|'approve'|'reject'|'undo'):Promise<void> {
  const response = await fetch('/task-review',{method:'POST',body:JSON.stringify({agent,task_id,revision,action})});
  const body = await response.json();
  if (!response.ok || body.error) throw new Error(body.error || 'Review could not be saved');
}
