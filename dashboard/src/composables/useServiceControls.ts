import { computed, onUnmounted, ref } from "vue";
import { scheduleShutdown, cancelShutdown, postponeShutdown, requestHotkeyPermission, requestDictationPermission } from "../api/client";
import type { Intents } from "./useIntents";

export function useServiceControls(intents: Intents) {
  const now = ref(Date.now());
  const timer = setInterval(() => (now.value = Date.now()), 500);
  onUnmounted(() => clearInterval(timer));
  const shutdownLabel = computed(() => {
    const at = intents.replica.value?.shutdown_at;
    if (!at) return null;
    const seconds = Math.max(0, Math.ceil(at - now.value / 1000));
    return seconds >= 60
      ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`
      : `${seconds}s`;
  });

  function shutdown(action: "Restart" | "Postpone" | "Cancel restart") {
    let deadline = action === "Cancel restart" ? 0 : undefined;
    return intents.run({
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
  }

  return {
    shutdownLabel, shutdown,
    shutdownPending: computed(() => intents.hasPrefix("shutdown")),
    grantHotkeys: () => intents.run({ key: "hotkeys-access", policy: "refuse",
      label: "Input Monitoring permission", send: requestHotkeyPermission }),
    grantDictation: () => intents.run({ key: "dictation-access", policy: "refuse",
      label: "Accessibility permission", send: requestDictationPermission }),
  };
}
