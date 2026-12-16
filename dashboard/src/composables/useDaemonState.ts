/** Daemon state as reactive refs: pushed over the state stream (#73), polled
 * from the REST API (legacy cadence: 400 ms) only while the stream is down. */

import { onMounted, onUnmounted, ref, toRaw, type Ref } from "vue";
import { createIntents, type Intents } from "./useIntents";
import { conversationActions } from "./conversationActions";
import { getEvents, getStatus, getUtterances, reportWarning, setActiveAgent, type DaemonEvent } from "../api/client";
import { openStateStream, type StateUpdate, type StreamHandle } from "../api/stateStream";
import { validStatusChange } from "../machines/chat";
import type { Character, DaemonStatus, Utterance } from "../types";
import { canonicalCharacter } from "../character";

import { conversationCharacter } from "./conversationCharacter";

import { conversationTimeline } from "./conversationTimeline";

const ERROR_LOG_SIZE = 20;
/** How long one status read may take before the daemon counts as gone. A busy
 * daemon (a transcription, a long synthesis) can answer slowly; marking it
 * offline tears down a healthy stream. A refused connection still counts at
 * once, and an answer that arrives after the limit still counts as contact. */
export const STATUS_READ_LIMIT_MS = 8000;

export interface DaemonState {
  intents: Intents;
  setTalkKey: (name: string, chord: string) => Promise<string | null>;
  status: Ref<DaemonStatus | null>;
  utterances: Ref<Utterance[]>; // the viewed agent's slice
  /** Which agent `utterances` was filtered for - set ATOMICALLY with the
   * list, unlike viewedAgent which can change mid-poll (#33 race). */
  utterancesFor: Ref<string | null>;
  allUtterances: Ref<Utterance[]>; // every agent — feeds unread badges
  character: Ref<Character | null>;
  characterPending: Readonly<Ref<boolean>>;
  characterError: Ref<string>;
  changeCharacter: (patch: Partial<Character>) => void;
  offline: Ref<boolean>;
  viewedAgent: Ref<string | null>;
  errors: Ref<DaemonEvent[]>; // newest last, errors only
  /** Failures so far, for the error cue. It only grows; the list is capped. */
  errorCount: Readonly<Ref<number>>;
  reportError: (kind: string, detail: string) => void;
  selectAgent: (name: string) => void;
  dismissAgent: (name: string) => void;
  restoreAgent: (name: string) => void;
  snoozeAgent: (name: string, until: number) => void;
  reorderAgents: (order: string[]) => void;
  pinAgent: (name: string, before?: string | null) => void;
  unpinAgent: (name: string) => void;
}

const CHARACTER_CACHE_KEY = "noisy.lastCharacter";

function readCachedCharacter(): Character | null {
  try {
    const raw = localStorage.getItem(CHARACTER_CACHE_KEY);
    return raw ? canonicalCharacter(JSON.parse(raw)) : null;
  } catch {
    return null;
  }
}

function cacheCharacter(c: Character | null) {
  try {
    if (c) localStorage.setItem(CHARACTER_CACHE_KEY, JSON.stringify(c));
  } catch {
    /* storage unavailable - the seed is a convenience, not state */
  }
}

type SharedDaemonState = DaemonState & { subscribe(): void; unsubscribe(): void };

function createDaemonState(pollMs: number): SharedDaemonState {
  const replica = ref<DaemonStatus | null>(null);
  const utterances = ref<Utterance[]>([]);
  const utterancesFor = ref<string | null>(null);
  const allUtterances = ref<Utterance[]>([]);
  // Seed the avatar from the last session so the widget never opens on the
  // default (red) portrait while the first /character round-trip is in
  // flight - the swap read as a broken flash on every app start.
  const offline = ref(false);
  const viewedAgent = ref<string | null>(null);
  const errors = ref<DaemonEvent[]>([]);
  const errorCount = ref(0);
  // One failed save can arrive over HTTP and the event stream, in either
  // order. Pair each diagnostic only once, even during bursts of saves.
  const pairedSettings = new WeakSet<DaemonEvent>();
  function appendError(event: DaemonEvent) {
    let counted = false;
    if (event.kind === "settings_error") {
      const match = errors.value.find(other =>
        other.kind === event.kind && (other.seq === 0) !== (event.seq === 0) &&
        Math.abs(other.ts - event.ts) < 2 && !pairedSettings.has(toRaw(other)));
      if (match) {
        pairedSettings.add(event.seq ? event : toRaw(match));
        if (!event.seq) return; // Keep the daemon's more useful diagnosis.
        errors.value = errors.value.filter(other => other !== match);
        counted = true;
      }
    }
    errors.value = [...errors.value, event].slice(-ERROR_LOG_SIZE);
    if (!counted) errorCount.value++;
  }
  function reportError(kind: string, detail: string) {
    appendError({ seq: 0, ts: Date.now() / 1000, kind, detail });
    // A refused save is in the trail already: the daemon saw it happen.
    if (kind !== "settings_error") leaveTrail(kind, detail);
  }
  /** Into the daemon's warnings trail (docs/warnings.md), which keeps only
   * what is safe to keep. Offline there is nobody to tell. */
  function leaveTrail(kind: string, detail: string) {
    if (!offline.value) void reportWarning(kind, detail).catch(() => {});
  }
  const intents = createIntents(replica, offline, reportError, () => void tick(true));
  const { status } = intents;
  const characters = conversationCharacter(viewedAgent, readCachedCharacter(), cacheCharacter,
    detail => reportError("character_save_error", detail), intents);
  const { character, pending: characterPending, error: characterError, change: changeCharacter } = characters;
  let lastEventSeq = 0;

  /* THE DAEMON'S active_agent IS THE SELECTION. There is no local pin.
   *
   * The dashboard and the companion are two Electron windows, so two renderer
   * processes, so two copies of this module - a module-level singleton can
   * only unify views inside ONE window (the browser float). A local "pinned"
   * flag that outlived the daemon's answer was therefore a second source of
   * truth per window, and the two windows drifted (#65). Now every window
   * follows the daemon; a click is an optimistic preview that holds only
   * until the daemon has answered, and status polled before that answer is
   * not allowed to overwrite it. */
  let readSequence = 0;
  let appliedThrough = 0;
  function invalidateReads() {
    appliedThrough = ++readSequence;
  }

  // Assumption detector: every observed status change must be a path in
  // the chat machine (see machines/chat.ts). A change the model can't
  // explain means the daemon and the model disagree — a bug for us to find,
  // nothing the user can act on, so it goes to the warnings trail only. Keyed
  // by id:started_at because a daemon restart reuses ids from 1.
  const lastStatuses = new Map<string, Pick<Utterance, "status" | "status_code" | "status_coded_text">>();
  function auditTransitions(all: Utterance[]) {
    for (const u of all) {
      if (u.role !== "user" && u.role !== "claude") continue;
      if (u.dictation) continue; // pasted into an app, never delivered: a lifecycle of its own
      const key = `${u.id}:${u.started_at}`;
      const prev = lastStatuses.get(key);
      if (prev?.status === u.status && prev.status_code === u.status_code && prev.status_coded_text === u.status_coded_text) continue;
      lastStatuses.set(key, { status: u.status, status_code: u.status_code, status_coded_text: u.status_coded_text });
      if (!prev || validStatusChange(u.role, prev, u)) continue;
      const detail = `#${u.id} ${u.role}: "${prev.status}" → "${u.status}"`;
      console.warn(`[chat-machine] unexpected transition ${detail}`);
      leaveTrail("machine_violation", detail);
    }
  }

  /* RENDER WHAT THE DAEMON SAYS. `apply` is the one place daemon state
   * enters this module - fed by the pushed WebSocket snapshot (#73) or, while
   * the socket is down, by the polling fallback. It replaces, never merges:
   * a tab the daemon no longer lists is gone from the strip on the next
   * frame, which is what made stale/duplicate tabs impossible. */
  function apply(s: DaemonStatus, all: Utterance[]) {
    replica.value = s;
    offline.value = false;
    armProbe();
    intents.applied(all);
    auditTransitions(all);
    allUtterances.value = all;
    showConversation(intents.hasPrefix("selection") ? viewedAgent.value : s.active_agent);
    characters.apply(s);
  }

  function showConversation(name: string | null) {
    viewedAgent.value = name;
    const all = allUtterances.value;
    utterances.value = conversationTimeline(all, name ?? undefined, name ? status.value?.conversations?.[name]?.created_at : undefined);
    utterancesFor.value = name;
  }

  /* Failures (STT/TTS errors) live in the daemon's event log, not in the
   * status. A v2 stream carries new entries; otherwise pull them on the side. */
  async function pullEvents() {
    try {
      ingestEvents(await getEvents(lastEventSeq));
    } catch {
      /* the next pull will try again */
    }
  }
  function ingestEvents(events: DaemonEvent[]) {
    const fresh = events.filter((e) => e.seq > lastEventSeq);
    if (!fresh.length) return;
    lastEventSeq = fresh[fresh.length - 1].seq;
    for (const event of fresh) {
      if (event.kind.endsWith("_error")) appendError(event);
    }
  }

  /* Polling fallback: used until the state stream is open, and again
   * whenever it drops. One unfiltered fetch serves both the viewed log and
   * the unread badges on background tabs. */
  async function tick(reconcile = false) {
    if (streamLive && !reconcile) {
      if (!eventsViaStream) await pullEvents(); // a v1 daemon streams no events
      return;
    }
    const read = ++readSequence;
    const deadline = setTimeout(() => {
      if (read > appliedThrough) lostContact();
    }, STATUS_READ_LIMIT_MS);
    try {
      const s = await getStatus();
      if (read <= appliedThrough) return;
      const all = streamLive ? allUtterances.value : await getUtterances();
      // Poll responses may arrive out of order. Stream updates and completed
      // switches also supersede every read that began before them.
      if (read <= appliedThrough) return;
      appliedThrough = read;
      apply(s, all);
      if (!streamLive || !eventsViaStream) await pullEvents();
    } catch {
      if (read > appliedThrough) lostContact();
    } finally {
      clearTimeout(deadline);
    }
  }

  // Browsers don't expose WebSocket ping frames. Probe a quiet connection
  // with a bounded status read. Retire a stalled stream so the next update
  // starts with a full snapshot instead of a patch against stale state.
  const QUIET_MS = 6000;
  let probe: ReturnType<typeof setTimeout> | undefined;
  function armProbe() {
    clearTimeout(probe);
    if (streamLive) probe = setTimeout(() => void tick(true), QUIET_MS);
  }
  // Reads already in flight stay valid: a late answer brings the replica back.
  function lostContact() {
    offline.value = true;
    if (streamLive) {
      stream?.close();
      streamLive = false;
      eventsViaStream = false;
      armProbe();
      syncPolling();
      stream = openStateStream(onStreamUpdate, onStreamLive);
    }
  }

  let streamLive = false;
  let eventsViaStream = false;
  let stream: StreamHandle | null = null;
  function onStreamUpdate(update: StateUpdate) {
    invalidateReads();
    apply(update.status, update.utterances);
    eventsViaStream = update.events !== null;
    if (update.events) {
      // A fresh snapshot replays the daemon's whole log; one that ends below
      // what we have seen comes from a restarted daemon numbering from 1.
      const newest = update.events.at(-1)?.seq ?? 0;
      if (update.fresh && newest < lastEventSeq) lastEventSeq = 0;
      ingestEvents(update.events);
    }
    syncPolling();
  }
  function onStreamLive(live: boolean) {
    invalidateReads();
    streamLive = live;
    armProbe();
    syncPolling();
    if (!live) tick(); // fall back at once, do not wait for the next interval
  }

  /* The interval runs only while something is not pushed: everything while
   * the stream is down, just the event log beside a v1 stream. */
  let timer: ReturnType<typeof setInterval> | undefined;
  let subscribers = 0;
  function syncPolling() {
    const needed = subscribers > 0 && (!streamLive || !eventsViaStream);
    if (needed && !timer) timer = setInterval(tick, pollMs);
    if (!needed && timer) {
      clearInterval(timer);
      timer = undefined;
    }
  }

  async function selectAgent(name: string) {
    if (!offline.value) showConversation(name);
    const switched = await intents.run({
      key: "selection", label: "Switch conversation", policy: "refuse", replace: true, timeout: 5500,
      kind: "tab_switch_failed",
      send: async () => {
        const active = await setActiveAgent(name);
        invalidateReads();
        if (active !== name) throw new Error("The requested conversation is unavailable.");
      },
      confirms: s => s.active_agent === name,
      failure: () => "Could not confirm the switch. Check the active conversation before speaking.",
    });
    if (intents.hasPrefix("selection")) return; // a newer click owns the preview
    showConversation(replica.value?.active_agent ?? null);
    if (!switched && !offline.value) {
      // A lost reply can still have moved the mic on a quiet stream.
      invalidateReads();
      void tick(true);
    }
  }

  function subscribe() {
    if (subscribers++ === 0) {
      tick();
      syncPolling();
      stream = openStateStream(onStreamUpdate, onStreamLive);
    }
  }
  function unsubscribe() {
    if (--subscribers === 0) {
      invalidateReads();
      stream?.close();
      stream = null;
      clearTimeout(probe);
      streamLive = false;
      eventsViaStream = false;
      syncPolling();
    }
  }

  return { status, utterances, utterancesFor, allUtterances, character, characterPending, characterError, changeCharacter, offline, viewedAgent, errors, errorCount, reportError, selectAgent, intents, ...conversationActions(intents), subscribe, unsubscribe };
}

/* ONE state per window, not one per component.
 *
 * This used to be a plain factory, so App.vue, CompanionView and the
 * dashboard's old Float button each built their own refs and their own poller. Sharing the
 * instance drops the redundant 400ms polling loops and keeps the views inside
 * a window in step. It does NOT make the dashboard and the desktop companion
 * agree - those are separate Electron windows and separate processes, each
 * with its own copy of `shared`. Agreement between windows comes from the
 * daemon's active_agent alone (see createDaemonState). */
let shared: SharedDaemonState | null = null;

export function useDaemonState(pollMs = 400): DaemonState {
  if (!shared) shared = createDaemonState(pollMs);
  const instance = shared;
  onMounted(() => instance.subscribe());
  onUnmounted(() => instance.unsubscribe());
  return instance;
}

/** Tests only: drop the shared instance so each case starts clean. */
export function resetDaemonState(): void {
  shared = null;
}
