import { computed, type Ref } from "vue";
import type { DaemonStatus } from "../types";

/** The timestamp marks the last tool boundary, not a heartbeat. The daemon
 * clears activity at turn end. An ended session cannot still be working. */
export function useAgentActivity(status: Ref<DaemonStatus | null>) {
  function activityFor(name: string | null) {
    if (!name || status.value?.agents_meta?.[name]?.online === false) return null;
    const activity = status.value?.activity?.[name];
    return activity?.text ? activity : null;
  }

  const thinking = computed(() => Object.keys(status.value?.activity ?? {}).filter(activityFor));
  const activityText = computed(() =>
    Object.fromEntries(thinking.value.map(name => [name, activityFor(name)!.text])),
  );
  return { thinking, activityText, activityFor };
}
