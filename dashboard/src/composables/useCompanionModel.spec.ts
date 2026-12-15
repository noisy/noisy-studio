import { ref } from "vue";
import { expect, it } from "vitest";
import { voiceMessageStates } from "../storybook/voiceMessageStates";
import type { DaemonStatus } from "../types";
import { useCompanionModel } from "./useCompanionModel";

function companion(snapshot: Partial<DaemonStatus> = {}) {
  const status = ref<DaemonStatus | null>(snapshot as DaemonStatus);
  const viewedAgent = ref<string | null>(null);
  const allUtterances = ref([
    voiceMessageStates.Delivered,
    { ...voiceMessageStates.Delivered, id: 2, agent: "session-2", role: "daemon" as const, status: "played" },
    { ...voiceMessageStates.Delivered, id: 3, agent: null, role: "system" as const },
  ]);
  const model = useCompanionModel({ status, viewedAgent, allUtterances, character: ref(null), offline: ref(false) });
  return { status, viewedAgent, model };
}

it("shows all conversations without a selection and switches immediately, omitting system annotations", () => {
  const { model, viewedAgent } = companion();
  expect(model.value.feed.map(card => card.id)).toEqual([1, 2]);
  viewedAgent.value = "session-2";
  expect(model.value.feed.map(card => card.id)).toEqual([2]);
  expect(model.value.feed[0].identity?.who).toBe("NOISY STUDIO");
});
