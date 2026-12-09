import { computed, type Ref } from "vue";
import { setRealtime } from "../api/client";
import type { DaemonStatus } from "../types";

export interface RealtimeMeter {
  contextTokens: number;
  contextLimitTokens: number;
  minutes: number;
  costUsd: number;
}

/** The Grok realtime front as the viewed conversation sees it (proof of
 * concept): live here, live elsewhere (by label), or off - and the daemon
 * calls that start it here or end it. */
export function useRealtimeFront(status: Ref<DaemonStatus | null>, viewedAgent: Ref<string | null>) {
  const live = computed(() => status.value?.realtime_agent ?? "");
  const here = computed(() => !!live.value && live.value === viewedAgent.value);
  const elsewhere = computed(() =>
    live.value && !here.value ? status.value?.agent_labels?.[live.value] ?? live.value : "");
  const available = computed(() => !!viewedAgent.value && !!status.value?.realtime_available);
  /** The live session's numbers, for the conversation it is live on only. */
  const meter = computed<RealtimeMeter | null>(() => {
    const stats = status.value?.realtime_stats;
    if (!stats || !stats.context_limit_tokens || stats.agent !== viewedAgent.value) return null;
    return {
      contextTokens: stats.context_tokens ?? 0,
      contextLimitTokens: stats.context_limit_tokens,
      minutes: stats.minutes ?? 0,
      costUsd: stats.cost_usd ?? 0,
    };
  });
  const start = () => (viewedAgent.value ? setRealtime(viewedAgent.value, true) : Promise.resolve());
  const stop = () => setRealtime("", false);
  /** The conversation Grok is live on ("" when none): its row says the agent works in the background. */
  return { agent: live, here, elsewhere, available, meter, start, stop };
}
