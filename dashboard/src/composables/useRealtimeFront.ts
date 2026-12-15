import { computed, type Ref } from "vue";
import { forgetRealtimeContext, keepRealtime, setRealtime } from "../api/client";
import type { Intents } from "./useIntents";
import type { DaemonStatus, RealtimeContextPart, RealtimeSessionReport } from "../types";

export interface RealtimeMeter {
  contextTokens: number;
  contextLimitTokens: number;
  minutes: number;
  costUsd: number;
  /** What fills the window, for the breakdown under the meter. */
  parts?: RealtimeContextPart[];
}

const sessionsIn = (status: DaemonStatus | null) => Object.values(status?.realtime_sessions ?? {});

/** Live sessions as the viewed conversation sees them. Several may be open,
 * one per conversation; the selected conversation's session hears the mic
 * ("live"), the others wait "parked". The daemon calls that start or wake
 * the viewed conversation's session, end it, or keep an unused one open. */
export function useRealtimeFront(status: Ref<DaemonStatus | null>, viewedAgent: Ref<string | null>, intents: Pick<Intents, "run">) {
  const viewed = computed<RealtimeSessionReport | null>(() =>
    viewedAgent.value ? status.value?.realtime_sessions?.[viewedAgent.value] ?? null : null);
  /** The viewed conversation has a live session (listening or parked). */
  const here = computed(() => !!viewed.value);
  const parked = computed(() => viewed.value?.state === "parked");
  /** Seconds until the viewed session closes for being unused, inside its warning minute. */
  const closingIn = computed(() => viewed.value?.closing_in ?? null);
  const available = computed(() => !!viewedAgent.value && !!status.value?.realtime_available);
  const meter = computed<RealtimeMeter | null>(() => {
    const session = viewed.value;
    if (!session?.context_limit_tokens) return null;
    return {
      contextTokens: session.context_tokens ?? 0,
      contextLimitTokens: session.context_limit_tokens,
      minutes: session.minutes ?? 0,
      costUsd: session.cost_usd ?? 0,
      parts: session.context_parts ?? [],
    };
  });
  /** The conversation whose session hears the mic ("" when none): its row
   * says the reasoning model works in the background. */
  const agent = computed(() => status.value?.realtime_agent ?? "");
  const parkedAgents = computed(() => sessionsIn(status.value).filter((s) => s.state === "parked").map((s) => s.agent));
  const closingAgents = computed(() => sessionsIn(status.value).filter((s) => s.closing_in != null).map((s) => s.agent));
  function sessionCommand(action: "Start" | "End" | "Keep open" | "Forget", id = "") {
    const name = viewedAgent.value;
    if (!name) return;
    return intents.run({
      key: `realtime:${name}`, label: `Real-time · ${action}`, policy: "refuse",
      send: () => {
        if (action === "Forget") return forgetRealtimeContext(name, id);
        if (action === "Keep open") return keepRealtime(name);
        return setRealtime(name, action === "Start");
      },
      confirms: snapshot => {
        const session = snapshot.realtime_sessions?.[name];
        if (action === "Forget") return !session?.context_parts?.some(part => part.id === id);
        if (action === "Keep open") return !!session && session.closing_in == null;
        return action === "Start" ? session?.state === "live" : !session;
      },
    });
  }
  return { agent, here, parked, closingIn, available, meter, parkedAgents, closingAgents,
    start: () => sessionCommand("Start"), stop: () => sessionCommand("End"),
    keep: () => sessionCommand("Keep open"), forget: (id: string) => sessionCommand("Forget", id) };
}
