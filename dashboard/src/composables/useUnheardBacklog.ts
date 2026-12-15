import { computed, type Ref } from "vue";
import { setAgentMuted, setVoiceMuted, skipUnheard, speakText, summarizeUnheard } from "../api/client";
import { statusToState } from "../machines/chat";
import { replaySpeechText } from "../components/bubbleStatus";
import type { DaemonStatus, Utterance } from "../types";
import type { Intents } from "./useIntents";

function alreadyQueued(error: unknown) {
  if (!(error instanceof Error && "skipped" in error && error.skipped)) throw error;
}

export function useUnheardBacklog(
  status: Ref<DaemonStatus | null>,
  utterances: Ref<Utterance[]>,
  viewedAgent: Ref<string | null>,
  intents: Pick<Intents, "run">,
) {
  const unheard = computed(() =>
    utterances.value.filter((u) => u.role === "claude" && statusToState("claude", u) === "unheard"),
  );
  const canSummarize = computed(() => {
    const agent = viewedAgent.value;
    return !agent || status.value?.agents_meta?.[agent]?.online !== false;
  });

  // One non-repeatable operation. Capture the target and cards before the
  // first await. No remaining step may run after a timeout or disconnect.
  function backlog(action: "Catch up" | "Skip unheard" | "Summarize") {
    const agent = viewedAgent.value ?? undefined;
    const muted = agent && status.value?.muted_agents?.includes(agent);
    const parked = [...unheard.value].sort(
      (a, b) => (a.committed_at || a.started_at) - (b.committed_at || b.started_at),
    );
    const ids = new Set(parked.map(u => u.id));
    return intents.run({
      key: `backlog:${agent}`, label: action, policy: "refuse",
      confirms: (s, all) => {
        if (s.voice_muted || (agent && s.muted_agents?.includes(agent))) return false;
        // A replay can wait behind other audio. Only skip/summary settle
        // every card immediately. New arrivals belong to the next batch.
        return action === "Catch up" || !all.some(u => ids.has(u.id) && statusToState("claude", u) === "unheard");
      },
      send: async check => {
        // Settle before unmuting. A refused summary leaves both mutes alone.
        if (action === "Skip unheard" && !(await skipUnheard(agent)).skipped)
          throw new Error("No unheard messages were skipped.");
        if (action === "Summarize" && !(await summarizeUnheard(agent)).summarized)
          throw new Error("No unheard messages were summarized.");
        check();
        await setVoiceMuted(false);
        if (agent && muted) {
          check();
          await setAgentMuted(agent, false);
        }
        // Unmute before replaying. Sequential, non-interrupting submissions
        // preserve the order even when other conversations start speaking.
        // A card already queued or playing is on its way: that one is done.
        if (action === "Catch up") for (const u of parked) {
          check();
          await speakText(replaySpeechText(u.text), u.id, agent, { interrupt: false }).catch(alreadyQueued);
        }
      },
    });
  }

  return { unheard, canSummarize, catchUp: () => backlog("Catch up"),
    skipAll: () => backlog("Skip unheard"), summarize: () => backlog("Summarize") };
}
