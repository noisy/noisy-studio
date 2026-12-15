import type { Meta, StoryObj } from '@storybook/vue3';
import type { DaemonStatus } from '../types';
import CompanionView from './CompanionView.vue';
import { resetScenario, type Scenario } from '../storybook/daemon.fixture';
import { waits } from '../storybook/waitingForUser.fixture';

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
/** Esc skips the Stop hook: activity past the cap no longer reads as working. */
export const InterruptedTurn = story('interrupted-turn');

/** The agent is stuck until you act in its own window: what it asks is in the
 * thread, and the head of any other stuck conversation wears the "?". */
export const AsksYou = story('conversation', { waiting_for_user: { codex: waits().question, claude: waits().permission } });

export const Focus = story('conversation', {
  listening_mode: 'focus', silenced_agents: ['claude', 'docs'], muted_agents: ['docs'],
  activity: { codex: { text: 'Checking retries', at: Date.now() / 1000 } },
});
/** Pinned mode: the pinned conversation (Code review) and the mic's (Codex)
 *  wear the heard mark; Documentation waits, quiet - the same rows the
 *  dashboard's list marks. */
export const Pinned = story('conversation', {
  listening_mode: 'pinned', pinned_agents: ['claude'], silenced_agents: ['docs'],
  agents_meta: {
    codex: { label: 'Codex', online: true, activated_at: 1, offline_since: null },
    claude: { label: 'Code review', online: true, activated_at: 2, offline_since: null },
    docs: { label: 'Documentation', online: true, activated_at: 3, offline_since: null },
  },
  queued_by_agent: { docs: 2 },
});
export const ConversationMuted = story('conversation', { muted_agents: ['codex'], silenced_agents: ['codex'] });
export const AllMuted = story('conversation', { listening_mode: 'focus', voice_muted: true, muted_agents: ['claude'] });

/** In a transparent window warnings survive mouse-out, while idle chrome fades. */
function transparent(scenario: Scenario, overrides: Partial<DaemonStatus> = {}): StoryObj {
  return {
    ...story(scenario, overrides),
    decorators: [() => ({ template: '<div class="companion-transparent" style="width:360px"><story /></div>' })],
  };
}
export const OfflineAtRest = transparent('offline');
export const MicMutedAtRest = transparent('conversation', { muted: true });
export const AllMutedAtRest = transparent('conversation', { voice_muted: true });
export const ConversationMutedAtRest = transparent('conversation', { muted_agents: ['codex'] });
export const WaitingAtRest = transparent('queued', { queued_by_agent: { codex: 2 } });
/** Stuck on you stays in sight like messages waiting. */
export const AsksAtRest = transparent('conversation', { waiting_for_user: { codex: waits().permission } });
/** Working fades with the idle chrome: the activity line in the thread says it. */
export const WorkingAtRest = transparent('long-tool');
export const EndedAtRest = transparent('conversation', { active_agent: 'docs' });
