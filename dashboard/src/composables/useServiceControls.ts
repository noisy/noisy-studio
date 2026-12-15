import { computed, onUnmounted, ref, shallowRef, watch } from "vue";
import { scheduleShutdown, cancelShutdown, postponeShutdown, requestHotkeyPermission, requestDictationPermission } from "../api/client";
import type { Intents } from "./useIntents";

export function useServiceControls(intents: Intents) {
  const now = ref(Date.now());
  const timer = setInterval(() => (now.value = Date.now()), 500);
  onUnmounted(() => clearInterval(timer));
  const shutdownAt = computed(() => intents.replica.value?.shutdown_at);
  const shutdownLabel = computed(() => {
    const at = shutdownAt.value;
    if (!at) return null;
    const seconds = Math.max(0, Math.ceil(at - now.value / 1000));
    return seconds >= 60
      ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
      : `${seconds}s`;
  });

  // An accepted "restart now" stays acknowledged until the daemon goes away:
  // it waits for idle first. Its stream may close before any frame shows the
  // accepted deadline, so the deadline from before the click counts too. Any
  // other deadline means it was postponed or cancelled elsewhere.
  const restartSent = ref(false);
  const accepted = shallowRef<{ before?: number; after: number } | null>(null);
  const restarting = computed(() => {
    if (restartSent.value) return true;
    const at = shutdownAt.value;
    return !!at && !!accepted.value && (at === accepted.value.before || at === accepted.value.after);
  });
  watch(restarting, still => { if (!still) accepted.value = null; });

  function shutdown(action: "Restart" | "Postpone" | "Cancel restart") {
    const before = shutdownAt.value;
    let deadline = action === "Cancel restart" ? 0 : undefined;
    const sent = intents.run({
      key: "shutdown", label: action, policy: "refuse",
      send: async () => {
        if (action === "Cancel restart") return cancelShutdown();
        const result = await (action === "Restart" ? scheduleShutdown(0) : postponeShutdown(60));
        deadline = result.shutdown_at;
        if (!deadline) throw new Error("No restart was scheduled.");
      },
      // Immediate restart can close the stream before another frame exists.
      confirms: action === "Restart" ? undefined : s => (s.shutdown_at ?? 0) === deadline,
    });
    // A restart refused at once (offline) never shows as under way.
    if (action !== "Restart" || !intents.hasPrefix("shutdown")) return sent;
    restartSent.value = true;
    return sent.then(ok => {
      if (ok && deadline) accepted.value = { before, after: deadline };
      restartSent.value = false;
      return ok;
    });
  }

  function permission(label: string, request: () => Promise<{ permission: string }>) {
    return intents.run({
      key: label, label, policy: "refuse",
      send: async () => {
        if ((await request()).permission !== "granted") {
          throw new Error("Access is still required. Check Privacy & Security in System Settings.");
        }
      },
    });
  }

  return {
    shutdownLabel, shutdown, restarting,
    shutdownPending: computed(() => intents.hasPrefix("shutdown")),
    grantHotkeys: () => permission("Input Monitoring", requestHotkeyPermission),
    grantDictation: () => permission("Accessibility", requestDictationPermission),
  };
}
