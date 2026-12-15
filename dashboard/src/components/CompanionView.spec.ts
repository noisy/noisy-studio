import { shallowMount } from "@vue/test-utils";
import { ref } from "vue";
import { expect, it, vi } from "vitest";
import type { DaemonStatus } from "../types";
import Companion from "./Companion.vue";
import CompanionView from "./CompanionView.vue";

const status = ref<DaemonStatus | null>(null);
vi.mock("../composables/useDaemonState", () => ({
  useDaemonState: () => ({
    status, offline: ref(false), allUtterances: ref([]), character: ref(null), viewedAgent: ref("a1"), intents: { run: vi.fn() },
  }),
}));
vi.mock("../composables/useMicStream", () => ({ useMicStream: () => ({ level: ref(0) }) }));

it("distinguishes a held key from capture and keeps the playback rail independent", async () => {
  status.value = {
    agents: {}, claude_speaking: true, recording: false,
    turn: { state: "user_speaking", owner: null, playback_active: false },
  } as unknown as DaemonStatus;
  const wrapper = shallowMount(CompanionView);
  const widget = wrapper.getComponent(Companion);
  expect(widget.props("mode")).toBe("on-air");
  status.value.recording = true;
  await wrapper.vm.$nextTick();
  expect(widget.props("mode")).toBe("user");
  status.value.turn = { state: "muted", owner: "a1", playback_active: true };
  await wrapper.vm.$nextTick();
  expect(widget.props("muted")).toBe(true);
  expect(widget.props("playbackActive")).toBe(true);
  status.value.turn = { state: "idle", owner: null, playback_active: false };
  await wrapper.vm.$nextTick();
  expect(widget.props("playbackActive")).toBe(false);
  expect(widget.props("mode")).toBe("idle");
  wrapper.unmount();
});
