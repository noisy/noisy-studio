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
export const Error=story('error');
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
