import type { Meta, StoryObj } from '@storybook/vue3';
import type { DaemonStatus } from '../types';
import CompanionView from './CompanionView.vue';
import { resetScenario, type Scenario } from '../storybook/daemon.fixture';

const meta: Meta = { title: 'Widget/CompanionView', component: CompanionView, parameters: { layout: 'fullscreen' } };
export default meta;
function story(scenario: Scenario, overrides: Partial<DaemonStatus> = {}): StoryObj {
  return { render: () => {
    resetScenario(scenario, overrides);
    return { components: { CompanionView }, template: '<div style="height:100dvh"><CompanionView /></div>' };
  } };
}
export const Conversation = story('conversation');
export const Handover = story('handover');
export const Recording = story('recording');
export const Muted = story('muted');

/** The desktop widget as the app shows it, Hide (–) at the bar's right end: the button sits
 * under the top band's drag layer, which must let its clicks through. A stand-in plays the
 * desktop shell here. */
export const DesktopWithHide: StoryObj = { render: () => {
  resetScenario('conversation');
  (window as unknown as { noisyShell?: object }).noisyShell = { hideWidget: () => console.info('hide widget') };
  return { components: { CompanionView }, template: '<div style="height:100dvh"><CompanionView /></div>' };
} };

export const BackgroundSpeaker = story('conversation', {
  turn: { state: 'agent_speaking', playback_active: true, owner: 'claude' },
  speaking_agents: ['codex', 'claude'],
});
export const EndedSelection = story('conversation', { active_agent: 'docs' });

export const LongToolRun = story('long-tool');

export const Focus = story('conversation', {
  listening_mode: 'focus', silenced_agents: ['claude', 'docs'], muted_agents: ['docs'],
  activity: { codex: { text: 'Checking retries', at: Date.now() / 1000 } },
});
export const ConversationMuted = story('conversation', { muted_agents: ['codex'], silenced_agents: ['codex'] });
export const AllMuted = story('conversation', { listening_mode: 'focus', voice_muted: true, muted_agents: ['claude'] });
