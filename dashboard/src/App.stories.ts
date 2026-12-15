import type { Meta, StoryObj } from '@storybook/vue3';
import App from './App.vue';
import { speechFixture } from './components/speechSettings.fixture';
import { waits } from './storybook/waitingForUser.fixture';
import type { DaemonStatus } from './types';
import { getStatus, resetScenario, setSpeechSettingsFixture, type Scenario } from './storybook/daemon.fixture';
const meta:Meta = {
  title: 'Dashboard/App', component:App, parameters:{layout:'fullscreen'},
};
export default meta;
function story(scenario:Scenario, overrides:Partial<DaemonStatus> = {}):StoryObj {
  return {render:()=>{ resetScenario(scenario, overrides); return {components:{App},template:'<App />'}; }};
}
export const Conversation=story('conversation');
// The open conversation asks with options; another one needs a permission.
export const AgentsWaitForYou=story('conversation', {waiting_for_user:{codex:waits().question,claude:waits().permission}});
// After blur, holding Space must not restart recording until a fresh press.
// Spaces in the message field remain text input. The play fails the story if
// the key's auto-repeat takes the lease again before keyup.
export const PushToTalkAfterBlur: StoryObj = {
  ...story('conversation'),
  play: async ({ canvasElement }) => {
    const view = canvasElement.ownerDocument.defaultView!;
    const held = async () => (await getStatus()).ptt_held;
    // Space talks only once the first status has arrived; press until it does.
    for (let tries = 0; tries < 50 && !(await held()); tries++) {
      view.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }));
      if (!(await held())) await new Promise(resolve => setTimeout(resolve, 20));
    }
    if (!(await held())) throw new globalThis.Error('Space never started push-to-talk');
    view.dispatchEvent(new Event('blur'));
    view.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space', repeat: true }));
    if (await held()) throw new globalThis.Error('Holding Space after blur restarted push-to-talk before keyup');
    view.dispatchEvent(new KeyboardEvent('keyup', { code: 'Space' }));
  },
};
export const LocalSpeech=story('local-speech');
export const Handover = story('handover');
export const Recording=story('recording');
export const Speaking=story('speaking');
export const Queued=story('queued');
export const Muted=story('muted');
export const Offline=story('offline');
// A failed clip is ours to look into (the warnings trail): the footer stays Ready.
export const Error=story('error');
// Only you can fix this one, so the footer names it until it works again.
export const NoMicrophone=story('no-microphone');
// Change the microphone or turn detection to see a refused preference.
export const SettingsFailed=story('settings-failed');
// Click another conversation to see the failed switch and confirmed recipient.
export const SwitchPending = story('switch-pending');
export const SwitchFailed=story('switch-failed');
export const Empty=story('empty');
// The last tab was closed: the pane goes with it, no tab-less conversation (#101).
export const LastTabClosed=story('no-tabs');
export const Setup=story('setup');
export const Shutdown=story('shutdown');
export const LongContent=story('long');

// A full dashboard, including the extra push-to-talk action, at laptop height.
export const Laptop:StoryObj = {
  ...story('conversation'),
  parameters: {
    viewport: {
      defaultViewport: 'laptop',
      viewports: {
        laptop: { name: 'Laptop 1280 × 800', styles: { width: '1280px', height: '800px' }, type: 'desktop' },
      },
    },
  },
};

export const RecoverSpeechSettings:StoryObj = {
  render: () => {
    resetScenario('setup');
    setSpeechSettingsFixture(speechFixture(), Object.assign(new globalThis.Error('Saved speech settings are unreadable or invalid. No fallback engine was selected.'), {recovery:{revision:'damaged-fixture',can_restore:true}}));
    return {components:{App},template:'<App />'};
  },
};

// The app has no instance badge; source endpoints clearly identify development.
function instanceStory(port: string): StoryObj {
  return {render: () => {
    resetScenario('conversation');
    return {components: {App}, setup: () => ({port}), template: '<App :instance-port="port" />'};
  }};
}
export const NativeApp = instanceStory('9765');
export const DevInstance = instanceStory('7765');
export const SourceCompatibilityPort = instanceStory('8765');

export const LongToolRun = story('long-tool');
/** Esc skips the Stop hook: activity past the cap no longer reads as working. */
export const InterruptedTurn = story('interrupted-turn');

// Exercise real controls against the isolated fixture. Pending commands
// complete after a short delay, so they can be tried repeatedly.
function action(scenario: Scenario, ...selectors: string[]): StoryObj {
  return {
    ...story(scenario),
    play: async ({ canvasElement }) => {
      for (const selector of selectors) {
        const control = () => canvasElement.querySelector<HTMLElement>(selector);
        for (let i = 0; i < 50 && !control(); i++) await new Promise(resolve => setTimeout(resolve, 30));
        if (!control()) throw new globalThis.Error(`Missing control ${selector}`);
        control()!.click();
      }
    },
  };
}

export const CharacterPending = action('settings-pending', '.voicecur', '.voicelist .row:not(.sel)');
export const CharacterRefused = action('settings-failed', '.voicecur', '.voicelist .row:not(.sel)');
export const AudioPending = action('settings-pending', 'button.agents:enabled');
export const AudioRefused = action('settings-failed', 'button.agents:enabled');
export const ReplayPending = action('settings-pending', 'button.replay');
export const ReplayRefused = action('settings-failed', 'button.replay');
export const LiveControlsPending = action('settings-pending', '.realtime button.live');
export const LiveControlsRefused = action('settings-failed', '.realtime button.live');
export const RestartPending = action('shutdown-pending', '.shutdown-bar button.now');
export const RestartRefused = action('shutdown-refused', '.shutdown-bar button.now');

export const PermissionRequired = story('permission-required');

// Pinned mode in the whole window (2026-12-15). "Code review" is pinned;
// the mic is on Codex, which is not: you opened it, the mic followed, so it
// is heard via the mic - the dashed badge in the header's middle segment,
// the "Pin" line on top of the conversation. It is not pinned by opening.
const PINNED_WORLD = {
  listening_mode: 'pinned' as const, pinned_agents: ['claude'], silenced_agents: [],
  agents_meta: {
    codex: { label: 'Codex', online: true, activated_at: 1, offline_since: null, project: 'noisy-studio' },
    claude: { label: 'Code review', online: true, activated_at: 2, offline_since: null, project: 'noisy-studio' },
    docs: { label: 'Documentation', online: true, activated_at: 3, offline_since: null, project: 'website' },
  },
};
function pinnedStory(scenario: Scenario, overrides: object = {}, ...selectors: string[]): StoryObj {
  return {
    render: () => { resetScenario(scenario, { ...PINNED_WORLD, silenced_agents: ['docs'], ...overrides }); return { components: { App }, template: '<App />' }; },
    play: async ({ canvasElement }) => {
      for (const selector of selectors) {
        const control = () => canvasElement.querySelector<HTMLElement>(selector);
        for (let i = 0; i < 50 && !control(); i++) await new Promise(resolve => setTimeout(resolve, 30));
        if (!control()) throw new globalThis.Error(`Missing control ${selector}`);
        control()!.click();
      }
    },
  };
}
/** Opened a conversation that is not pinned: heard via the mic, with a clear Pin. */
export const PinnedOpenedUnpinned = pinnedStory('conversation');
/** The mic on a pinned conversation: the Pinned section, its badge with the green bar. */
export const PinnedMode = pinnedStory('conversation', { active_agent: 'claude', silenced_agents: ['codex', 'docs'] });
/** The header's "+" picker over the window. */
export const PinnedPicker = pinnedStory('conversation', {}, '.pinadd:enabled');
/** Pin asked, not confirmed yet: shown at once, the ticker says it is pending. */
export const PinPending = pinnedStory('settings-pending', {}, '.pinline-act.pin');
/** Pin refused: the preview is taken back and the failure is shown. */
export const PinRefused = pinnedStory('settings-failed', {}, '.pinline-act.pin');
// The widest header: four pinned, a fifth conversation at the mic. Used to
// sweep window widths - the logo and the controls must never overlap.
const CROWD: [string, string, string][] = [['codex', 'Codex', 'noisy-studio'], ['claude', 'Code review', 'noisy-studio'], ['docs', 'Documentation', 'website'], ['rel', 'Release notes', 'noisy-studio'], ['lim', 'Provider limits', 'atlas-api'], ['ci', 'CI flake hunt', 'atlas-api']];
/** Four pinned and the mic on a fifth: the header at its widest. */
export const PinnedCrowded = pinnedStory('conversation', {
  agents: Object.fromEntries(CROWD.map(([id], i) => [id, i + 1])), agent_labels: Object.fromEntries(CROWD.map(([id, label]) => [id, label])),
  agents_meta: Object.fromEntries(CROWD.map(([id, label, project], i) => [id, { label, online: true, activated_at: i + 1, offline_since: null, project }])),
  agent_voices: Object.fromEntries(CROWD.map(([id], i) => [id, ['lux', 'eve', 'rex'][i % 3]])),
  pinned_agents: ['claude', 'docs', 'rel', 'lim'], active_agent: 'codex', silenced_agents: ['ci'],
});
