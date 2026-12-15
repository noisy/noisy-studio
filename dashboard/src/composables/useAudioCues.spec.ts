/** #33: switching agent tabs must be silent — a view change is the user
 * navigating, not conversation events. */

import { beforeEach, describe, expect, it, vi } from "vitest";
import { nextTick, ref } from "vue";
import { waits } from "../storybook/waitingForUser.fixture";
import type { DaemonStatus, Utterance } from "../types";
import { useAudioCues } from "./useAudioCues";

vi.mock("./cueSounds", () => ({
  playCue: vi.fn(),
  startRecordingHum: vi.fn(),
  stopRecordingHum: vi.fn(),
  HUM_DEFAULT_VOLUME: 0.25,
}));
import { playCue } from "./cueSounds";

function utterance(id: number, role: string): Utterance {
  return {
    id,
    role,
    status: "played",
    text: `utterance ${id}`,
    detail: "",
    cost_usd: 0,
    agent: null,
    started_at: 0,
    updated_at: 0,
    committed_at: 0,
  } as Utterance;
}

describe("useAudioCues on tab switch", () => {
  beforeEach(() => {
    vi.mocked(playCue).mockClear();
    localStorage.clear();
  });

  it("stays silent when the viewed agent changes, even with shared cards", async () => {
    const utterances = ref<Utterance[]>([utterance(1, "claude")]);
    const status = ref<DaemonStatus | null>(null);
    const viewedAgent = ref<string | null>("alpha");
    useAudioCues(utterances, status, ref(0), viewedAgent);

    // Tab switch to a view that SHARES card 1 (broadcast announce) and
    // adds an unseen claude card — the id-swap fallback alone would blip.
    viewedAgent.value = "beta";
    utterances.value = [utterance(1, "claude"), utterance(2, "claude")];
    await nextTick();
    expect(playCue).not.toHaveBeenCalled();
  });

  it("still cues a genuinely new claude card within one view", async () => {
    const utterances = ref<Utterance[]>([utterance(1, "claude")]);
    const status = ref<DaemonStatus | null>(null);
    const viewedAgent = ref<string | null>("alpha");
    const { prefs } = useAudioCues(utterances, status, ref(0), viewedAgent);
    prefs.value.cues.claude = true; // defaults OFF now - opt in for the test

    // Prime the baseline: the watcher only sees mutations, and the very
    // first snapshot is treated as history backfill (never cued).
    utterances.value = [utterance(1, "claude")];
    await nextTick();

    utterances.value = [utterance(1, "claude"), utterance(2, "claude")];
    await nextTick();
    expect(playCue).toHaveBeenCalledWith("claude");
  });

  it("stays silent through the in-flight-poll race (#33 third life)", async () => {
    // Sequence: user clicks a tab; a poll STARTED for the old tab lands
    // first (list unchanged, marker still old agent), THEN the next poll
    // delivers the new tab's list together with the new marker. Neither
    // step may cue - keying on viewedAgent (which flips instantly) did.
    const utterances = ref<Utterance[]>([utterance(1, "claude")]);
    const status = ref<DaemonStatus | null>(null);
    const utterancesFor = ref<string | null>("alpha");
    useAudioCues(utterances, status, ref(0), utterancesFor);

    utterances.value = [utterance(1, "claude")]; // prime baseline (alpha)
    await nextTick();

    // late old-tab poll: same list, marker still alpha
    utterances.value = [utterance(1, "claude")];
    await nextTick();

    // next poll: beta's list + marker, atomically
    utterancesFor.value = "beta";
    utterances.value = [utterance(7, "claude"), utterance(8, "claude")];
    await nextTick();
    expect(playCue).not.toHaveBeenCalled();
  });
});

describe("the listening hum during a real-time session", () => {
  it("runs for as long as a real-time session holds the mic, not only while speech is heard", async () => {
    const { startRecordingHum, stopRecordingHum } = await import("./cueSounds");
    vi.mocked(startRecordingHum).mockClear();
    vi.mocked(stopRecordingHum).mockClear();
    localStorage.clear();
    const status = ref<DaemonStatus | null>({ muted: false, recording: false, detection_mode: "auto", realtime_agent: "" } as DaemonStatus);
    useAudioCues(ref([]), status, ref(0), ref("alpha"));

    status.value = { ...status.value!, realtime_agent: "alpha" };
    await nextTick();
    const startedWithoutSpeech = vi.mocked(startRecordingHum).mock.calls.length;
    status.value = { ...status.value!, realtime_agent: "" };
    await nextTick();

    expect([startedWithoutSpeech, vi.mocked(stopRecordingHum).mock.calls.length > 0]).toEqual([1, true]);
  });
});

describe("an agent that stops until you act", () => {
  const { question, permission } = waits(1000, 0);
  const cuesFor = async (...snapshots: (DaemonStatus["waiting_for_user"] | null)[]) => {
    vi.mocked(playCue).mockClear();
    localStorage.clear();
    const status = ref<DaemonStatus | null>(null);
    useAudioCues(ref([]), status, ref(0), ref("viewed"));
    for (const waiting_for_user of snapshots) {
      status.value = waiting_for_user === null ? null : { waiting_for_user } as DaemonStatus;
      await nextTick();
    }
    return vi.mocked(playCue).mock.calls.map(([cue]) => cue);
  };

  it("cues once, whichever conversation it is", async () => {
    expect(await cuesFor({}, { other: question }, { other: { ...question } })).toEqual(["asks"]);
  });

  it("cues again for the next question, not when a wait ends and an older one is left", async () => {
    expect(await cuesFor({ other: question }, { other: { ...permission, since: 1001 } }, { other: question }, {})).toEqual(["asks"]);
  });

  it("is silent about what already waits when the dashboard opens or reconnects", async () => {
    expect(await cuesFor({ other: question }, null, { other: question })).toEqual([]);
  });

  it("can be switched off in Settings, Sounds", async () => {
    vi.mocked(playCue).mockClear();
    const status = ref({ waiting_for_user: {} } as DaemonStatus);
    const { prefs } = useAudioCues(ref([]), status, ref(0), ref(null));
    prefs.value.cues.asks = false;
    status.value = { waiting_for_user: { other: question } } as unknown as DaemonStatus;
    await nextTick();

    expect(playCue).not.toHaveBeenCalled();
  });
});
