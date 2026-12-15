import { shallowMount } from '@vue/test-utils';
import { ref } from 'vue';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { createIntents } from "./composables/useIntents";
import App from './App.vue';
import StageLive from './components/StageLive.vue';
import SettingsView from './components/SettingsView.vue';
import { setPtt, requestDictationPermission } from './api/client';
import { useSettingsNav } from './composables/useSettingsNav';
import { getStatus, getUtterances, resetScenario } from './storybook/daemon.fixture';

let daemon: Record<string, unknown>;
vi.mock('./composables/useDaemonState', () => ({ useDaemonState: () => daemon }));
vi.mock('./composables/useMicStream', () => ({ useMicStream: () => ({ level: ref(0) }) }));
vi.mock('./composables/useAudioCues', () => ({ useAudioCues: () => ({ prefs: ref({ cues:{} }), enabled: ref(false) }) }));
vi.mock('./api/client', async () => ({ ...await vi.importActual('./api/client'), requestDictationPermission: vi.fn(), getTaskProgress: vi.fn(async () => ({threads:{}})), setPtt: vi.fn(async () => {}), getDevices: vi.fn(async () => []) }));
beforeEach(async () => {
  vi.useFakeTimers();
  resetScenario('shutdown');
  const status = await getStatus();
  daemon = { status: ref(status), utterances: ref([]), allUtterances: ref(await getUtterances()), utterancesFor: ref('codex'), character: ref({ voice:'lux' }), characterPending: ref(false), characterError: ref(''), offline: ref(false), viewedAgent: ref('codex'), errors: ref([]), changeCharacter: vi.fn(), selectAgent: vi.fn(), dismissAgent: vi.fn(), restoreAgent: vi.fn(), snoozeAgent: vi.fn(), reorderAgents: vi.fn(), clearErrors: vi.fn() };
  daemon.intents = createIntents(ref(status), daemon.offline as import("vue").Ref<boolean>, vi.fn(), vi.fn());
  vi.mocked(setPtt).mockClear();
  useSettingsNav().open.value = false; // one per window: each test is a fresh window
});
afterEach(() => vi.useRealTimers());
// Stage lives in Settings > Appearance now, not in the header. HudPanel
// renders its slot so the stubbed SettingsView inside it can be reached.
const MOUNT = { global: { stubs: { ConversationRail: { template: '<aside><slot /></aside>' }, HudPanel: { template: '<section><slot /></section>' } } } };
async function enterStage(wrapper: ReturnType<typeof shallowMount>) {
  expect(wrapper.findAll('button').some(button => button.text() === 'Stage ↗')).toBe(false);
  await wrapper.findAll('button').find(button => button.text() === 'Settings')!.trigger('click');
  wrapper.getComponent(SettingsView).vm.$emit('openStage');
  await wrapper.vm.$nextTick();
}
it('enters and exits Stage while keeping restart controls and the microphone recipient', async () => {
  const wrapper = shallowMount(App, MOUNT);
  await enterStage(wrapper);
  expect(wrapper.findComponent(StageLive).exists()).toBe(true);
  expect(wrapper.get('.hud').attributes('style')).toContain('display: none');
  expect(wrapper.findComponent({ name:'ShutdownBanner' }).exists()).toBe(true);
  wrapper.getComponent(StageLive).vm.$emit('exit');
  await wrapper.vm.$nextTick();
  expect(wrapper.findComponent(StageLive).exists()).toBe(false);
  expect(daemon.selectAgent).not.toHaveBeenCalled();
  wrapper.unmount();
});
it('releases a Stage Space hold even when keyup lands on a select and when the window loses focus', async () => {
  const wrapper = shallowMount(App, MOUNT);
  await enterStage(wrapper);
  window.dispatchEvent(new KeyboardEvent('keydown', { code:'Space', bubbles:true }));
  const picker = document.createElement('select');
  document.body.appendChild(picker);
  picker.dispatchEvent(new KeyboardEvent('keyup', { code:'Space', bubbles:true }));
  vi.advanceTimersByTime(1000);
  expect(vi.mocked(setPtt).mock.calls).toEqual([[true],[false]]);
  window.dispatchEvent(new KeyboardEvent('keydown', { code:'Space', bubbles:true }));
  window.dispatchEvent(new Event('blur'));
  vi.advanceTimersByTime(1000);
  expect(vi.mocked(setPtt).mock.calls).toEqual([[true],[false],[true],[false]]);
  picker.remove();
  wrapper.unmount();
});

it('binds both agent indicators to the actual speaker and clears them during pause', async () => {
  const status = ref({ ...await getStatus(), speaking_agents: ['claude'],
    turn: { state: 'agent_speaking', owner: 'codex', playback_active: true } as import('./types').Turn });
  daemon.status = status;
  const wrapper = shallowMount(App, MOUNT);
  const tabs = wrapper.getComponent({ name: 'AgentTabs' });
  const persona = wrapper.getComponent({ name: 'VoicePersona' });
  expect(tabs.props('speaking')).toEqual(['codex']);
  expect(persona.props('speaking')).toBe(true);
  status.value.turn = { state: 'idle', owner: null, playback_active: false };
  await wrapper.vm.$nextTick();
  expect(tabs.props('speaking')).toEqual([]);
  expect(persona.props('speaking')).toBe(false);
  wrapper.unmount();
});

it("keeps pending and refused commands visible over Stage", async () => {
  const wrapper = shallowMount(App, MOUNT);
  await enterStage(wrapper);
  const intents = daemon.intents as ReturnType<typeof createIntents>;
  intents.run({ policy: "refuse", label: "Restart", key: "restart", send: () => new Promise(() => {}) });
  await wrapper.vm.$nextTick();
  const ticker = wrapper.getComponent({ name: "IntentTicker" });
  expect(ticker.props("labels")).toEqual(["Restart"]);
  await vi.advanceTimersByTimeAsync(3000);
  expect(ticker.props("failure")).toContain("Restart");
  wrapper.unmount();
});

it("previews mute on the header while offline without sending a command", async () => {
  (daemon.offline as import("vue").Ref<boolean>).value = true;
  const intents = daemon.intents as ReturnType<typeof createIntents>;
  daemon.status = intents.status;
  const wrapper = shallowMount(App, MOUNT);
  const header = wrapper.getComponent({ name: "HeaderVoiceControls" });
  header.vm.$emit("toggleAgentsMute");
  await wrapper.vm.$nextTick();
  expect(header.props("status").voice_muted).toBe(true);
  expect(intents.replica.value?.voice_muted).toBe(false);
  expect(intents.labels.value).toEqual(["Agent audio"]);
  wrapper.unmount();
});

it("queues an offline mic mute as pending on the button, never as muted", async () => {
  (daemon.offline as import("vue").Ref<boolean>).value = true;
  const intents = daemon.intents as ReturnType<typeof createIntents>;
  daemon.status = intents.status;
  const wrapper = shallowMount(App, MOUNT);
  const header = wrapper.getComponent({ name: "HeaderVoiceControls" });
  header.vm.$emit("toggleMute");
  await wrapper.vm.$nextTick();
  expect([header.props("status").muted, header.props("micPending"), intents.labels.value]).toEqual([false, true, ["Microphone mute"]]);
  wrapper.unmount();
});

it("renders an externally paused clip from the snapshot", async () => {
  const status = ref({ ...await getStatus(), playing_utterance_id: 4, playback_paused: true });
  daemon.status = status;
  const wrapper = shallowMount(App, MOUNT);
  const log = wrapper.getComponent({ name: "ConversationLog" });
  expect(log.props("playbackPaused")).toBe(true);
  status.value.playback_paused = false;
  await wrapper.vm.$nextTick();
  expect(log.props("playbackPaused")).toBe(false);
  wrapper.unmount();
});

it("reports an offline Space press in Stage and never takes the mic", async () => {
  (daemon.offline as import("vue").Ref<boolean>).value = true;
  const wrapper = shallowMount(App, MOUNT);
  await enterStage(wrapper);
  window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space" }));
  await wrapper.vm.$nextTick();
  expect(setPtt).not.toHaveBeenCalled();
  expect(wrapper.getComponent({ name: "IntentTicker" }).props("failure")).toContain("offline");
  wrapper.unmount();
});

it("leaves the countdown and controls available after an offline restart request", async () => {
  (daemon.offline as import("vue").Ref<boolean>).value = true;
  const wrapper = shallowMount(App, MOUNT);
  const banner = wrapper.getComponent({ name: "ShutdownBanner" });
  banner.vm.$emit("restartNow");
  await wrapper.vm.$nextTick();
  expect([banner.props("pending"), banner.props("restarting")]).toEqual([false, false]);
  expect(wrapper.getComponent({ name: "IntentTicker" }).props("failure")).toContain("Restart");
  wrapper.unmount();
});

it("shows a missing permission even when the prompt endpoint succeeds", async () => {
  vi.mocked(requestDictationPermission).mockResolvedValueOnce({ permission: "missing", active: false });
  const wrapper = shallowMount(App, MOUNT);
  await wrapper.get(".settings-toggle").trigger("click");
  wrapper.getComponent(SettingsView).vm.$emit("grantDictation");
  await vi.advanceTimersByTimeAsync(1);
  expect(wrapper.getComponent({ name: "IntentTicker" }).props("failure")).toContain("Accessibility");
  wrapper.unmount();
});
