import { computed, type Ref } from "vue";
import type { DaemonStatus } from "../types";

/** How long activity counts as work with no new hook event. The hooks set
 * activity at every tool step and the daemon clears it at turn end, but a
 * turn interrupted with Esc never sends Stop, so nothing would clear it.
 * The timestamp marks the last tool boundary, not a heartbeat: a single
 * tool run under this age still reads as working. */
export const ACTIVITY_STALE_S = 600;

/** One rule for the tabs, the log and the widget. An ended session cannot
 * still be working, and neither can one stuck until you act. The age is read when a daemon snapshot arrives; the
 * stream refreshes at least every second while any conversation exists. */
export function useAgentActivity(status: Ref<DaemonStatus | null>) {
  function activityFor(name: string | null) {
    if (!name || status.value?.agents_meta?.[name]?.online === false || status.value?.waiting_for_user?.[name]) return null;
    const activity = status.value?.activity?.[name];
    if (!activity?.text || Date.now() / 1000 - activity.at >= ACTIVITY_STALE_S) return null;
    return activity;
  }

  const thinking = computed(() => Object.keys(status.value?.activity ?? {}).filter(activityFor));
  const activityText = computed(() =>
    Object.fromEntries(thinking.value.map(name => [name, activityFor(name)!.text])),
  );
  return { thinking, activityText, activityFor };
}
