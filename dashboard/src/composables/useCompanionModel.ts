import { computed } from "vue";
import type { CompanionAgent } from "../components/Companion.vue";
import { agentOutput, agentState } from "../agentState";
import { useRealtimeFront } from "./useRealtimeFront";
import { orderAgents } from "../components/agentOrder";
import { limitSettledHistory, type Speakers } from "../conversationCard";
import { resolveTurn, speakingAgents } from "../turn";
import { useAgentActivity } from "./useAgentActivity";
import { conversationTimeline } from "./conversationTimeline";
import { useConversationFeed } from "./useConversationFeed";
import type { DaemonState } from "./useDaemonState";
import type { Intents } from "./useIntents";

const HISTORY_CARDS_SHOWN = 12;

// The widget only reads real-time state, but the front runs its actions as intents.
type CompanionState = Pick<DaemonState, "status" | "offline" | "allUtterances" | "character" | "viewedAgent">
  & { intents: Pick<Intents, "run"> };

/** The native window and browser PiP render the same live conversation. */
export function useCompanionModel({ status, offline, allUtterances, character, viewedAgent, intents }: CompanionState) {
  // Follow selection immediately, even before the next daemon snapshot.
  const mine = computed(() => conversationTimeline(allUtterances.value, viewedAgent.value ?? undefined));
  // The cards read only the speaker maps. One computed per map keeps its
  // identity across snapshots (the state stream shares unchanged branches),
  // so a clock or meter update does not rebuild every card.
  const speakerColors = computed(() => status.value?.speaker_colors);
  const speakerLabels = computed(() => status.value?.speaker_labels);
  const speakerStyles = computed<Speakers>(() => ({ speaker_colors: speakerColors.value, speaker_labels: speakerLabels.value }));
  const { cards } = useConversationFeed(mine, speakerStyles);
  const feed = computed(() => limitSettledHistory(cards.value, HISTORY_CARDS_SHOWN));

  const speakers = computed(() => speakingAgents(status.value));
  const playingHere = computed(() => !!viewedAgent.value && speakers.value.includes(viewedAgent.value));
  const { thinking, activityFor } = useAgentActivity(status);
  const realtime = useRealtimeFront(status, viewedAgent, intents);
  const agents = computed<CompanionAgent[]>(() => {
    const s = status.value;
    if (!s) return [];
    const signals = {
      ...agentOutput(s), speaking: speakers.value, thinking: thinking.value,
      live: realtime.agent.value, parkedLive: realtime.parkedAgents.value, closingLive: realtime.closingAgents.value,
    };
    return orderAgents(Object.keys(s.agents ?? {}), s.agents_meta).map((name) => ({
      name,
      label: s.agents_meta?.[name]?.label ?? s.agent_labels?.[name] ?? "",
      ...agentState(name, signals, s.agents_meta?.[name]?.online),
      voice: s.agent_voices?.[name] ?? "rex",
      active: name === viewedAgent.value,
    }));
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
    voiceMuted: !!status.value?.voice_muted,
    offline: offline.value,
    voice: character.value?.voice ?? "rex",
    feed: feed.value,
    activity: activityFor(viewedAgent.value)?.text ?? null,
    agents: agents.value,
  } as const));
}
