import { computed } from "vue";
import type { CompanionAgent } from "../components/Companion.vue";
import { orderAgents } from "../components/agentOrder";
import { limitSettledHistory } from "../conversationCard";
import { resolveTurn, speakingAgents } from "../turn";
import { conversationTimeline } from "./conversationTimeline";
import { useConversationFeed } from "./useConversationFeed";
import type { DaemonState } from "./useDaemonState";

const HISTORY_CARDS_SHOWN = 12;
const ACTIVITY_FRESH_S = 20;

type CompanionState = Pick<DaemonState, "status" | "offline" | "allUtterances" | "character" | "viewedAgent">;

/** The native window and browser PiP render the same live conversation. */
export function useCompanionModel({ status, offline, allUtterances, character, viewedAgent }: CompanionState) {
  // Follow selection immediately, even before the next daemon snapshot.
  const mine = computed(() => conversationTimeline(allUtterances.value, viewedAgent.value ?? undefined));
  const { cards } = useConversationFeed(mine, status);
  const feed = computed(() => limitSettledHistory(cards.value, HISTORY_CARDS_SHOWN));

  const speakers = computed(() => speakingAgents(status.value));
  const playingHere = computed(() => !!viewedAgent.value && speakers.value.includes(viewedAgent.value));
  const agents = computed<CompanionAgent[]>(() => {
    const s = status.value;
    if (!s) return [];
    return orderAgents(Object.keys(s.agents ?? {}), s.agents_meta).map((name) => ({
      name,
      label: s.agents_meta?.[name]?.label ?? s.agent_labels?.[name] ?? "",
      online: s.agents_meta?.[name]?.online ?? true,
      speaking: speakers.value.includes(name),
      voice: s.agent_voices?.[name] ?? "rex",
      active: name === viewedAgent.value,
      unread: (s.queued_by_agent?.[name] ?? 0) > 0,
      waiting: s.queued_by_agent?.[name] ?? 0,
    }));
  });

  const activity = computed(() => {
    const a = status.value?.activity?.[viewedAgent.value ?? ""];
    if (!a?.text) return null;
    return Date.now() / 1000 - a.at < ACTIVITY_FRESH_S ? a.text : null;
  });

  const turn = computed(() => status.value && resolveTurn(status.value));
  const mode = computed(() => {
    switch (turn.value?.state) {
      case "agent_speaking": return playingHere.value ? "claude" : "idle";
      case "handover": return "handover";
      case "user_speaking": return status.value?.recording ? "user" : "on-air";
      default: return "idle";
    }
  });

  return computed(() => ({
    mode: mode.value,
    playbackActive: playingHere.value,
    muted: turn.value?.state === "muted",
    voiceMuted: status.value?.voice_muted || (!!viewedAgent.value && status.value?.muted_agents?.includes(viewedAgent.value)),
    offline: offline.value,
    voice: character.value?.voice ?? "rex",
    feed: feed.value,
    activity: activity.value,
    agents: agents.value,
  } as const));
}
