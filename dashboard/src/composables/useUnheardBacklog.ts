import { computed, type Ref } from "vue";
import { setAgentMuted, setVoiceMuted, skipUnheard, speakText, summarizeUnheard } from "../api/client";
import { statusToState } from "../machines/chat";
import { replaySpeechText } from "../components/bubbleStatus";
import type { DaemonStatus, Utterance } from "../types";

const swallow = () => {};

/** The conversation's parked (unheard) backlog and the ways out of it.
 * Every exit fires daemon calls only; the next snapshot reflects reality. */
export function useUnheardBacklog(
  status: Ref<DaemonStatus | null>,
  utterances: Ref<Utterance[]>,
  viewedAgent: Ref<string | null>,
) {
  const unheard = computed(() =>
    utterances.value.filter((u) => u.role === "claude" && statusToState("claude", u) === "unheard"),
  );

  // Every exit means "from now on I listen live": lift BOTH the global
  // voice mute and this conversation's own mute, so the next message
  // plays instead of parking and reopening the catch-up row.
  async function listenLive(agent: string | null) {
    await setVoiceMuted(false).catch(swallow);
    if (agent && (status.value?.muted_agents ?? []).includes(agent)) {
      await setAgentMuted(agent, false).catch(swallow);
    }
  }

  // Catch up: unmute FIRST (or the replays would park as unheard again),
  // then queue every parked message in arrival order; the playback queue
  // serializes them, each stoppable with its ⏹.
  async function catchUp() {
    await listenLive(viewedAgent.value);
    // Sequential awaits + interrupt:false — parallel POSTs can arrive out of
    // order and an interrupting replay would jump the queue, so a batch
    // catch-up must do neither (it played last-before-previous once).
    const parked = [...unheard.value].sort(
      (a, b) => (a.committed_at || a.started_at) - (b.committed_at || b.started_at),
    );
    for (const u of parked) {
      await speakText(replaySpeechText(u.text), u.id, undefined, { interrupt: false }).catch(swallow);
    }
  }

  // Skip-all: the mirror of catch-up — settle the parked queue unplayed in
  // one daemon call, THEN unmute (the other order could still start a card
  // that was pending when the button was clicked).
  async function skipAll() {
    const agent = viewedAgent.value;
    await skipUnheard(agent ?? undefined).catch(swallow);
    await listenLive(agent);
  }

  // Summarize: the daemon settles the backlog and asks the agent for ONE
  // squashed retelling, then we unmute so that retelling is heard. A
  // refusal (session offline) leaves the backlog and the mutes untouched.
  async function summarize() {
    const agent = viewedAgent.value;
    const asked = await summarizeUnheard(agent ?? undefined).then(() => true, () => false);
    if (asked) await listenLive(agent);
  }

  // Only a live session can retell anything.
  const canSummarize = computed(() => {
    const agent = viewedAgent.value;
    return !agent || status.value?.agents_meta?.[agent]?.online !== false;
  });

  return { unheard, catchUp, skipAll, summarize, canSummarize };
}
