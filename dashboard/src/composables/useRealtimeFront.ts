import { computed, type Ref } from "vue";
import { setRealtime } from "../api/client";
import type { DaemonStatus } from "../types";

/** The Grok realtime front as the viewed conversation sees it (proof of
 * concept): live here, live elsewhere (by label), or off - and the daemon
 * calls that start it here or end it. */
export function useRealtimeFront(status: Ref<DaemonStatus | null>, viewedAgent: Ref<string | null>) {
  const live = computed(() => status.value?.realtime_agent ?? "");
  const here = computed(() => !!live.value && live.value === viewedAgent.value);
  const elsewhere = computed(() =>
    live.value && !here.value ? status.value?.agent_labels?.[live.value] ?? live.value : "");
  const available = computed(() => !!viewedAgent.value && !!status.value?.realtime_available);
  const start = () => (viewedAgent.value ? setRealtime(viewedAgent.value, true) : Promise.resolve());
  const stop = () => setRealtime("", false);
  return { here, elsewhere, available, start, stop };
}
