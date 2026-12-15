import { computed, inject, shallowReactive, shallowRef, ref, triggerRef, type InjectionKey, type Ref } from "vue";
import type { DaemonStatus, Utterance } from "../types";

type Intent = {
  label: string;
  policy: "queue" | "refuse";
  key: string;
  group?: string;
  // Rapid recipient switches supersede each other, but cannot replay offline.
  replace?: boolean;
  // Routine repeats (a push-to-talk renewal) stay out of the pending labels;
  // their failures are still reported.
  quiet?: boolean;
  // An inline form shows its own failure. It is reported once (the footer
  // ticker), never repeated in the corner notice.
  inline?: boolean;
  onFailure?: (detail: string) => void;
  send: (check: () => void) => Promise<unknown>;
  preview?: (snapshot: DaemonStatus) => Partial<DaemonStatus>;
  // Commands without a durable snapshot field (e.g. queueing speech) have
  // only the command acknowledgement. Never infer playback from acceptance.
  confirms?: (snapshot: DaemonStatus, all: readonly Utterance[]) => boolean;
  timeout?: number;
  kind?: string;
  failure?: (reason: unknown) => string;
};
type Entry = { intent: Intent; finish: (ok: boolean) => void; check?: () => void; cancelWait?: () => void };
const CONFIRM_MS = 3000;
const OFFLINE = "Voice service offline. Reconnect and try again.";
const TIMEOUT = "No confirmation from the voice service. Check the current state and retry.";

export function createIntents(
  replica: Ref<DaemonStatus | null>,
  offline: Ref<boolean>,
  report: (kind: string, detail: string) => void,
  reconcile: () => void,
) {
  const pending = shallowReactive(new Map<string, Entry>());
  const sending = new Set<string>();
  const failure = ref("");
  let failedKey = "";
  let frame = 0;
  // The last applied utterance list, for forms that confirm a receipt later.
  const utterances = shallowRef<readonly Utterance[]>([]);
  const labels = computed(() => [...new Set([...pending.values()].filter(e => !e.intent.quiet).map(e => e.intent.label))]);
  const status = computed(() => {
    let shown = replica.value;
    if (shown) for (const { intent } of pending.values()) {
      if (intent.preview) shown = { ...shown, ...intent.preview(shown) };
    }
    return shown;
  });

  function fail(intent: Intent, reason: unknown) {
    const storage = reason instanceof Error && "status" in reason && reason.status === 503 && intent.kind === "preference_error";
    const detail = typeof reason === "string" ? reason : intent.failure?.(reason)
      ?? (reason instanceof Error ? reason.message : "The voice service refused the request.");
    const message = `${intent.label} · ${detail}`;
    if (!intent.inline) {
      failedKey = intent.key;
      failure.value = message;
    }
    intent.onFailure?.(detail);
    report(storage ? "settings_error" : intent.kind ?? "command_error", message);
  }

  // At most one POST per setting in flight. A newer preview immediately
  // replaces the old one, including during an offline interval.
  function run(intent: Intent): Promise<boolean> {
    const { key } = intent;
    if (failedKey === key) failure.value = "";
    if (offline.value && intent.policy === "refuse") {
      fail(intent, OFFLINE);
      return Promise.resolve(false);
    }
    const busy = pending.get(key);
    if (busy && intent.policy === "refuse" && !intent.replace) {
      // A repeat of the same action (a double-click) is already on its way.
      // Another action sharing the key is refused, and says what it waits on.
      if (busy.intent.label !== intent.label) fail(intent, `${busy.intent.label} is still in progress.`);
      return Promise.resolve(false);
    }
    const previous = pending.get(key);
    previous?.cancelWait?.();
    previous?.finish(false);
    return new Promise(resolve => {
      pending.set(key, { intent, finish: resolve });
      dispatch(key);
    });
  }

  function dispatch(key: string) {
    const current = pending.get(key);
    if (!current || current.check) return;
    const entry = current;
    const group = entry.intent.group ?? key;
    if (sending.has(group)) return;
    const { intent } = entry;
    if (offline.value) {
      if (intent.policy === "refuse") {
        pending.delete(key);
        fail(intent, OFFLINE);
        entry.finish(false);
      }
      return;
    }
    sending.add(group);
    let released = false;
    function release() {
      if (released) return;
      released = true;
      sending.delete(group);
      for (const [next, queued] of pending) {
        if ((queued.intent.group ?? next) === group) dispatch(next);
      }
    }
    const before = frame;
    let acknowledged = false;
    let observed = false;
    let done = false;
    const timer = setTimeout(() => settle(TIMEOUT), intent.timeout ?? CONFIRM_MS);
    function settle(error?: unknown) {
      if (done) return;
      done = true;
      clearTimeout(timer);
      if (pending.get(key) !== entry) return release();
      pending.delete(key);
      release();
      if (error !== undefined) fail(intent, error);
      entry.finish(error === undefined);
    }
    // A changed preference in the stream confirms the edit even when
    // its HTTP reply is lost. For a no-op, an unrelated frame proves
    // nothing. And a one-shot command still needs its own receipt.
    const confirms = intent.confirms;
    const needsReceipt = intent.policy === "refuse" || !replica.value || confirms?.(replica.value, utterances.value);
    if (confirms) entry.check = () => {
      const snapshot = replica.value;
      if (snapshot && frame > before && confirms(snapshot, utterances.value)) observed = true;
      if (observed && (acknowledged || !needsReceipt)) settle();
    };
    async function send() {
      try {
        await intent.send(() => {
          if (done || offline.value) throw new Error(done ? TIMEOUT : OFFLINE);
        });
        if (done) return;
        if (!entry.check || pending.get(key) !== entry) return settle();
        acknowledged = true;
        entry.cancelWait = () => clearTimeout(timer);
        release();
        entry.check();
        if (!done) reconcile(); // unchanged value on a quiet stream
      } catch (reason) {
        settle(reason ?? "The request failed.");
      }
    }
    void send();
  }

  function applied(all: readonly Utterance[] = []) {
    // An utterance-only patch reuses the same status object.
    frame++;
    utterances.value = all;
    triggerRef(utterances); // a patch may reuse the same list
    for (const [key, entry] of [...pending]) {
      if (entry.check) entry.check();
      else dispatch(key);
    }
  }

  // Inline forms already render their own busy state and specific errors.
  // Give them the same offline and timeout handling while preserving results.
  // The reply settles the request: a form that also wants to see its change
  // in a snapshot watches `utterances` itself, so a quiet stream never turns
  // an accepted request into a failed one.
  async function request<T>(label: string, send: () => Promise<T>): Promise<T> {
    let value!: T;
    let cause: unknown;
    let detail = "The previous request is still in progress.";
    const ok = await run({ key: label, label, policy: "refuse", inline: true, timeout: 30000,
      send: async () => { value = await send(); },
      failure: reason => { cause = reason; return "Request failed. Check the details and retry."; },
      onFailure: reported => { detail = reported; },
    });
    if (!ok) throw cause ?? new Error(detail);
    return value;
  }

  const hasPrefix = (prefix: string) => [...pending.keys()].some(key => key.startsWith(prefix));
  return { replica, utterances, hasPrefix, status, labels, failure, run, applied, request };
}

export type Intents = ReturnType<typeof createIntents>;
export const intentKey: InjectionKey<Intents> = Symbol("dashboard intents");
export function useIntentRequest(): Intents["request"] {
  const intents = inject(intentKey, null);
  // Standalone forms have no stream. They show errors inline and still
  // need bounded requests (including in the standalone diagnostics window).
  if (intents) return intents.request;
  const standalone = createIntents(ref(null), ref(false), () => {}, () => {});
  return (label, send) => standalone.request(label, send);
}
