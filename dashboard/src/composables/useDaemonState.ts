/** Daemon state as reactive refs: pushed over the state stream (#73), polled
 * from the REST API (legacy cadence: 400 ms) only while the stream is down. */

import { onMounted, onUnmounted, ref, toRaw, type Ref } from "vue";
import {
  getEvents, getStatus, getUtterances, setActiveAgent, dismissAgent as apiDismissAgent, restoreAgent as apiRestoreAgent, snoozeAgent as apiSnoozeAgent, reorderAgents as apiReorderAgents, type DaemonEvent,
} from "../api/client";
import { openStateStream, type StateUpdate, type StreamHandle } from "../api/stateStream";
import { validStatusChange } from "../machines/chat";
import type { Character, DaemonStatus, Utterance } from "../types";
import { canonicalCharacter } from "../character";

import { conversationCharacter } from "./conversationCharacter";

import { conversationTimeline } from "./conversationTimeline";

const ERROR_LOG_SIZE = 20;

export interface DaemonState {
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
  clearErrors: () => void;
  reportError: (kind: string, detail: string) => void;
  selectAgent: (name: string) => void;
  dismissAgent: (name: string) => void;
  restoreAgent: (name: string) => void;
  snoozeAgent: (name: string, until: number) => void;
  reorderAgents: (order: string[]) => void;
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
  const status = ref<DaemonStatus | null>(null);
  const utterances = ref<Utterance[]>([]);
  const utterancesFor = ref<string | null>(null);
  const allUtterances = ref<Utterance[]>([]);
  // Seed the avatar from the last session so the widget never opens on the
  // default (red) portrait while the first /character round-trip is in
  // flight - the swap read as a broken flash on every app start.
  const offline = ref(false);
  const viewedAgent = ref<string | null>(null);
  const errors = ref<DaemonEvent[]>([]);
  // One failed save can arrive over HTTP and the event stream, in either
  // order. Pair each diagnostic only once, even during bursts of saves.
  const pairedSettings = new WeakSet<DaemonEvent>();
  function appendError(event: DaemonEvent) {
    if (event.kind === "settings_error") {
      const match = errors.value.find(other =>
        other.kind === event.kind && (other.seq === 0) !== (event.seq === 0) &&
        Math.abs(other.ts - event.ts) < 2 && !pairedSettings.has(toRaw(other)));
      if (match) {
        pairedSettings.add(event.seq ? event : toRaw(match));
        if (!event.seq) return; // Keep the daemon's more useful diagnosis.
        errors.value = errors.value.filter(other => other !== match);
      }
    }
    errors.value = [...errors.value, event].slice(-ERROR_LOG_SIZE);
  }
  function reportError(kind: string, detail: string) {
    appendError({ seq: 0, ts: Date.now() / 1000, kind, detail });
  }
  const characters = conversationCharacter(viewedAgent, readCachedCharacter(), cacheCharacter,
    detail => reportError("character_save_error", detail));
  const { character, pending: characterPending, error: characterError, change: changeCharacter } = characters;
  let lastEventSeq = 0;
  function clearErrors() {
    errors.value = [];
  }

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
  let selecting = false;
  let nextSelection: string | null = null;
  let readSequence = 0;
  let appliedThrough = 0;
  function invalidateReads() {
    appliedThrough = ++readSequence;
  }

  // Assumption detector: every observed status change must be a path in
  // the chat machine (see machines/chat.ts). A change the model can't
  // explain means the daemon and the model disagree — surface it in the
  // error ticker instead of silently rendering nonsense. Keyed by
  // id:started_at because a daemon restart reuses ids from 1.
  const lastStatuses = new Map<string, Pick<Utterance, "status" | "status_code" | "status_coded_text">>();
  let violationSeq = 0;
  function auditTransitions(all: Utterance[]) {
    for (const u of all) {
      if (u.role !== "user" && u.role !== "claude") continue;
      const key = `${u.id}:${u.started_at}`;
      const prev = lastStatuses.get(key);
      if (prev?.status === u.status && prev.status_code === u.status_code && prev.status_coded_text === u.status_coded_text) continue;
      lastStatuses.set(key, { status: u.status, status_code: u.status_code, status_coded_text: u.status_coded_text });
      if (!prev || validStatusChange(u.role, prev, u)) continue;
      const detail = `#${u.id} ${u.role}: "${prev.status}" → "${u.status}"`;
      console.warn(`[chat-machine] unexpected transition ${detail}`);
      errors.value = [
        ...errors.value,
        { seq: --violationSeq, ts: Date.now() / 1000, kind: "machine_violation", detail },
      ].slice(-ERROR_LOG_SIZE);
    }
  }

  /* RENDER WHAT THE DAEMON SAYS. `apply` is the one place daemon state
   * enters this module - fed by the pushed WebSocket snapshot (#73) or, while
   * the socket is down, by the polling fallback. It replaces, never merges:
   * a tab the daemon no longer lists is gone from the strip on the next
   * frame, which is what made stale/duplicate tabs impossible. */
  function apply(s: DaemonStatus, all: Utterance[], askedAt: number) {
    status.value = s;
    offline.value = false;
    auditTransitions(all);
    allUtterances.value = all;
    showConversation(selecting ? viewedAgent.value : s.active_agent);
    characters.apply(s, askedAt);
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
    const failures = fresh.filter((e) => e.kind.endsWith("_error"));
    failures.forEach(appendError);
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
    try {
      const askedAt = Date.now();
      const s = await getStatus();
      if (read <= appliedThrough) return;
      const all = streamLive ? allUtterances.value : await getUtterances();
      // Poll responses may arrive out of order. Stream updates and completed
      // switches also supersede every read that began before them.
      if (read <= appliedThrough) return;
      appliedThrough = read;
      apply(s, all, askedAt);
      if (!streamLive || !eventsViaStream) await pullEvents();
    } catch {
      if (read > appliedThrough && !streamLive) offline.value = true;
    }
  }

  let streamLive = false;
  let eventsViaStream = false;
  let stream: StreamHandle | null = null;
  function onStreamUpdate(update: StateUpdate) {
    invalidateReads();
    apply(update.status, update.utterances, Date.now());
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

  function selectAgent(name: string) {
    nextSelection = name;
    viewedAgent.value = name;
    if (!selecting) void sendSelections();
  }

  async function sendSelections() {
    selecting = true;
    while (nextSelection !== null) {
      const name = nextSelection;
      nextSelection = null;
      const previous = status.value;
      try {
        const active = await setActiveAgent(name);
        invalidateReads();
        const changedDuringSwitch = status.value !== previous && status.value?.active_agent !== active;
        if (status.value) status.value = { ...status.value, active_agent: active };
        if (nextSelection === null) {
          showConversation(active);
          if (changedDuringSwitch) void tick(true);
        }
      } catch {
        invalidateReads();
        if (nextSelection !== null) continue;
        showConversation(status.value?.active_agent ?? null);
        errors.value = [...errors.value, {
          seq: 0, ts: Date.now() / 1000, kind: "tab_switch_failed",
          detail: `Could not confirm the switch to '${status.value?.agent_labels?.[name] ?? name}'. Check the active conversation before speaking.`,
        }].slice(-ERROR_LOG_SIZE);
        // The daemon may have switched before the HTTP reply was lost.
        // A quiet stream might never send another update.
        void tick(true);
      }
    }
    selecting = false;
  }

  function reorderAgents(order: string[]) {
    apiReorderAgents(order)
      .catch(() => {})
      .finally(() => tick());
  }

  function dismissAgent(name: string) {
    if (viewedAgent.value === name) viewedAgent.value = null;
    apiDismissAgent(name)
      .catch((error: unknown) => {
        // A refused close must be VISIBLE. Swallowing it made the ✕ look
        // broken whenever the daemon said no (or was mid-restart).
        errors.value = [
          ...errors.value,
          { seq: 0, ts: Date.now() / 1000, kind: "tab_close_failed",
            detail: `Could not close '${status.value?.agent_labels?.[name] ?? name}': ${(error as Error)?.message ?? error}` },
        ].slice(-ERROR_LOG_SIZE);
      })
      .finally(() => tick());
  }

  function restoreAgent(name: string) {
    apiRestoreAgent(name)
      .catch((error: unknown) => {
        errors.value = [
          ...errors.value,
          { seq: 0, ts: Date.now() / 1000, kind: "tab_restore_failed",
            detail: `Could not restore '${status.value?.settled_agents?.items.find((item) => item.name === name)?.label ?? name}': ${(error as Error)?.message ?? error}` },
        ].slice(-ERROR_LOG_SIZE);
      })
      .finally(() => tick());
  }

  function snoozeAgent(name: string, until: number) {
    if (viewedAgent.value === name) viewedAgent.value = null;
    apiSnoozeAgent(name, until)
      .catch((error: unknown) => {
        errors.value = [
          ...errors.value,
          { seq: 0, ts: Date.now() / 1000, kind: "tab_snooze_failed",
            detail: `Could not snooze '${status.value?.agent_labels?.[name] ?? name}': ${(error as Error)?.message ?? error}` },
        ].slice(-ERROR_LOG_SIZE);
      })
      .finally(() => tick());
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
      streamLive = false;
      eventsViaStream = false;
      syncPolling();
    }
  }

  return { status, utterances, utterancesFor, allUtterances, character, characterPending, characterError, changeCharacter, offline, viewedAgent, errors, clearErrors, reportError, selectAgent, dismissAgent, restoreAgent, snoozeAgent, reorderAgents, subscribe, unsubscribe };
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
