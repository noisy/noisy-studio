import type { Meta, StoryObj } from '@storybook/vue3';
import App from './App.vue';
import { speechFixture } from './components/speechSettings.fixture';
import { resetScenario, setSpeechSettingsFixture, type Scenario } from './storybook/daemon.fixture';
const meta:Meta = {
  title: 'Dashboard/App', component:App, parameters:{layout:'fullscreen'},
};
export default meta;
function story(scenario:Scenario):StoryObj {
  return {render:()=>{ resetScenario(scenario); return {components:{App},template:'<App />'}; }};
}
export const Conversation=story('conversation');
// After blur, holding Space must not restart recording until a fresh press.
// Spaces in the message field remain text input.
export const PushToTalkAfterBlur: StoryObj = {
  ...story('conversation'),
  play: ({ canvasElement }) => {
    const view = canvasElement.ownerDocument.defaultView!;
    view.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }));
    view.dispatchEvent(new Event('blur'));
    view.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space', repeat: true }));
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

// Open the voice picker or Character. Changes stay marked until confirmed.
export const CharacterPending = story('settings-pending');
export const CharacterRefused = story('settings-failed');
export const AudioPending = story('settings-pending');
export const AudioRefused = story('settings-failed');

// Replay any agent bubble, then use its transport controls.
export const ReplayPending = story('settings-pending');
export const ReplayRefused = story('settings-failed');

// Hold Space or start a real-time session in the rail.
export const LiveControlsPending = story('settings-pending');
export const LiveControlsRefused = story('settings-failed');
export const RestartPending = story('shutdown-pending');
export const RestartRefused = story('shutdown-refused');
