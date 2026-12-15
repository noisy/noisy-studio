import { resolve } from 'node:path';
import { readFileSync } from 'node:fs';
import { mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import Companion from './Companion.vue';
import { waits } from '../storybook/waitingForUser.fixture';
beforeEach(()=> {
  vi.stubGlobal('requestAnimationFrame', ()=>1);
  vi.stubGlobal('cancelAnimationFrame', vi.fn());
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  vi.stubGlobal('matchMedia', ()=>({matches:true}));
});
afterEach(()=>vi.unstubAllGlobals());
describe('Companion state and routing',()=>{
  it('hides paths in the session header and rail without changing the selected identity',async()=>{
    const wrapper=mount(Companion,{props:{agents:[
      {name:'/private/example/session-1',label:'/private/example/session-1',voice:'lux',active:true},
      {name:'/private/example/session-2',voice:'eve'},
    ]}});
    const buttons=wrapper.findAll('button[aria-pressed]');
    expect(buttons.map(button=>button.attributes('aria-label'))).toEqual(['New conversation','New conversation']);
    expect(wrapper.text()).not.toContain('/private/');
    await buttons[1].trigger('mouseenter');
    expect(wrapper.text()).not.toContain('/private/');
    await buttons[1].trigger('click');
    expect(wrapper.emitted('select')).toEqual([['/private/example/session-2']]);
    wrapper.unmount();
  });
  it.each([
    [{mode:'handover'},'Taking the mic'],[{mode:'on-air'},'On air'],
    [{offline:true},'Offline'],[{muted:true},'Microphone muted'],[{voiceMuted:true},'All agents muted'],[{mode:'user'},'Recording'],[{mode:'claude'},'Speaking'],[{activity:'Checking tests'},'Working'],[{},'Ready'],
  ])('labels state %j', (props,label)=>{
    const wrapper=mount(Companion,{props:props as Record<string,never>});
    expect(wrapper.get('[role="status"]').text()).toBe(label);
    wrapper.unmount();
  });
  it('selects the exact agent identity from an accessible session button',async()=>{
    const wrapper=mount(Companion,{props:{agents:[{name:'codex-session',label:'Code review',voice:'lux',active:true},{name:'claude-session',label:'Release review',voice:'eve'}]}});
    await wrapper.get('button[aria-label="Release review"]').trigger('click');
    expect(wrapper.emitted('select')).toEqual([['claude-session']]);
    wrapper.unmount();
  });
  it('shows the standalone waiting count independently of pending message arrays',()=>{
    const wrapper=mount(Companion,{props:{waiting:12}});
    expect(wrapper.get('.waiting').text()).toBe('9+');
    expect(wrapper.get('[role="status"]').text()).toBe('12 waiting');
    wrapper.unmount();
  });
});

/* Guard for #63. Chromium computes the desktop window's drag region from the
 * UNCLIPPED box of every element declaring -webkit-app-region, so a no-drag on
 * anything that scrolls inside .thread is subtracted from the title bar the
 * moment it scrolls out of view. The stylesheet is asserted as text because
 * happy-dom neither applies SFC styles nor knows about app regions. */
describe('Companion desktop drag region', () => {
  const source = readFileSync(resolve(process.cwd(), 'src/components/Companion.vue'), 'utf8');
  const appRegionRules = [...source.matchAll(/^([^{\n][^{]*)\{[^}]*-webkit-app-region[^}]*\}/gm)].map(m => m[1].trim());
  it('declares app regions somewhere (the guard has something to guard)', () => {
    expect(appRegionRules.length).toBeGreaterThan(0);
  });
  it('never puts no-drag on scrolled thread content', () => {
    for (const selector of appRegionRules) {
      expect(selector, selector).not.toMatch(/\.msg\b/);
      // A bare `button` also reaches the buttons inside bubbles.
      for (const part of selector.split(',')) {
        if (/\bbutton\b/.test(part)) expect(part.trim(), part).toMatch(/\.rail\b/);
      }
    }
  });
  it('excludes the thread container itself', () => {
    expect(appRegionRules.some(s => /\.thread\s*$/.test(s))).toBe(true);
  });
  it('leaves what the real-time model sent the reasoning model out of the compact thread',()=>{
    const feed=[
      {id:1,role:'user',text:'Jak idą testy?',zone:'done'},
      {id:2,role:'user',text:'[REAL-TIME MODEL] Krzysztof rozmawia teraz głosowo z real-time modelem, który zna tę rozmowę. Real-time model przekazuje w jego imieniu: «Jak idą testy?».',zone:'done'},
      {id:3,role:'claude',text:'Wszystkie przechodzą.',zone:'done'},
    ];
    const wrapper=mount(Companion,{props:{feed} as unknown as Record<string,never>});
    expect(wrapper.findAll('.msgs .txt').map(t=>t.text())).toEqual(['Jak idą testy?','Wszystkie przechodzą.']);
    wrapper.unmount();
  });
  it('offers Hide on the desktop widget bar only when the shell provides it',async()=>{
    const hideWidget=vi.fn();
    vi.stubGlobal('noisyShell',{hideWidget});
    const desktop=mount(Companion,{props:{draggable:true}});
    await desktop.get('.hide-widget').trigger('click');
    vi.stubGlobal('noisyShell',undefined);
    const browser=mount(Companion,{props:{draggable:true}});

    expect([hideWidget.mock.calls.length,browser.find('.hide-widget').exists()]).toEqual([1,false]);
    desktop.unmount(); browser.unmount();
  });
});


it('keeps the playback rail lit when only the microphone is muted', async () => {
  const wrapper = mount(Companion, { props: { muted: true, playbackActive: true } });
  expect(wrapper.get('[role="status"]').text()).toBe('Microphone muted');
  expect(wrapper.get('.rail.right').classes()).toContain('active');
  await wrapper.setProps({ playbackActive: false });
  expect(wrapper.get('.rail.right').classes()).not.toContain('active');
  wrapper.unmount();
});

it('distinguishes an ended selection from a speaking background conversation', async () => {
  const wrapper = mount(Companion, { props: { agents: [
    { name: 'a1', label: 'Notes', voice: 'lux', active: true, online: false },
    { name: 'a2', label: 'Review', voice: 'eve', speaking: true },
  ] } });
  expect(wrapper.get('[role="status"]').text()).toBe('Ended');
  expect(wrapper.get('.head.ended').attributes('aria-label')).toBe('Notes · Ended');
  expect(wrapper.get('.head.speaking').attributes('aria-label')).toBe('Review · Speaking');
  await wrapper.get('.head.ended').trigger('mouseenter');
  expect(wrapper.get('.avatar-tip').text()).toBe('Notes · Ended');
  wrapper.unmount();
});

it('counts only queued speech and respects a zero on the selected portrait', async () => {
  const agent = { name: 'a1', voice: 'lux', active: true };
  const wrapper = mount(Companion, { props: {
    feed: [{ id: 1, role: 'user', text: 'Please check.', zone: 'pending', statusLabel: 'Awaiting agent' }],
  } });
  expect(wrapper.get('.pending').text()).toContain('Awaiting agent');
  expect(wrapper.get('[role="status"]').text()).toBe('Ready');
  await wrapper.setProps({ waiting: 4, agents: [{ ...agent, waiting: 0 }] });
  expect(wrapper.find('.waiting').exists()).toBe(false);
  expect(wrapper.get('[role="status"]').text()).toBe('Ready');
  await wrapper.setProps({ agents: [{ ...agent, waiting: 2 }] });
  expect(wrapper.get('.waiting').text()).toBe('2');
  expect(wrapper.get('[role="status"]').text()).toBe('2 waiting');
  wrapper.unmount();
});

it('separates all-agent mute from hand mute and shows which other conversations are quiet', async () => {
  const wrapper = mount(Companion, { props: { agents: [
    { name: 'a1', voice: 'lux', active: true, muted: true, waiting: 3 },
    { name: 'a2', voice: 'eve', quiet: true, waiting: 2 },
    { name: 'a3', voice: 'rex', heard: true, working: true },
  ] } });
  expect(wrapper.get('[role="status"]').text()).toBe('Conversation muted');
  expect(wrapper.find('.current .mutespk').exists()).toBe(true);
  expect(wrapper.get('.quiet .waiting').text()).toBe('2');
  expect(wrapper.find('.quiet .mutespk').exists()).toBe(false);
  expect(wrapper.get('.heard').classes()).toContain('think');
  await wrapper.setProps({ voiceMuted: true });
  expect(wrapper.get('[role="status"]').text()).toBe('All agents muted');
  expect(wrapper.find('.current .mutespk').exists()).toBe(true);
  wrapper.unmount();
});

it('prioritizes speaking, then waiting, then a working Focus speaker', async () => {
  const a = { name: 'a1', voice: 'lux', active: true, heard: true, working: true };
  const wrapper = mount(Companion, { props: { agents: [a], activity: 'Checking tests' } });
  expect(wrapper.get('[role="status"]').text()).toBe('Working');
  expect(wrapper.find('.heard').exists()).toBe(true);
  await wrapper.setProps({ agents: [{ ...a, waiting: 3 }] });
  expect(wrapper.get('[role="status"]').text()).toBe('3 waiting');
  expect(wrapper.find('.heard').exists()).toBe(false);
  await wrapper.setProps({ mode: 'claude' });
  expect(wrapper.get('[role="status"]').text()).toBe('Speaking');
  wrapper.unmount();
});

it.each([
  [{ offline: true }, 'Offline'],
  [{ muted: true }, 'Microphone muted'],
  [{ voiceMuted: true }, 'All agents muted'],
  [{ muted: true, voiceMuted: true }, 'Mic and all agents muted'],
  [{ agents: [{ name: 'a1', voice: 'lux', active: true, muted: true }] }, 'Conversation muted'],
  [{ agents: [{ name: 'a1', voice: 'lux', active: true, online: false }] }, 'Ended'],
  [{ waiting: 2 }, '2 waiting'],
] satisfies [Partial<InstanceType<typeof Companion>['$props']>, string][])('keeps %j visible in the transparent window without hover', async (props, label) => {
  const wrapper = mount(Companion, { props: { draggable: true } });
  expect(wrapper.get('.companion-header').classes()).not.toContain('persistent');
  await wrapper.setProps({ ...props });
  expect(wrapper.get('.companion-header.persistent [role="status"]').text()).toBe(label);
  if ('offline' in props) expect(wrapper.text()).not.toContain('Start talking');
  wrapper.unmount();
});

it.each([
  [{}, 'Ready'],
  [{ activity: 'Checking tests' }, 'Working'],
] satisfies [Partial<InstanceType<typeof Companion>['$props']>, string][])('lets %j fade with the idle chrome in the transparent window', (props, label) => {
  const wrapper = mount(Companion, { props: { draggable: true, ...props } });
  expect([wrapper.get('[role="status"]').text(), wrapper.get('.companion-header').classes('persistent')]).toEqual([label, false]);
  wrapper.unmount();
});

it('gives a real-time head the tab\'s bolt: violet while working, dim when parked, amber when closing, red when muted', () => {
  const wrapper = mount(Companion, { props: { agents: [
    { name: 'a1', label: 'Notes', voice: 'lux', active: true, live: true, working: true },
    { name: 'a2', label: 'Review', voice: 'eve', parked: true, closing: true },
    { name: 'a3', label: 'Docs', voice: 'rex', parked: true, muted: true },
  ] } });
  const heads = wrapper.findAll('.head');
  expect(heads.map(head => [head.get('.output-mark').classes(), head.attributes('aria-label')])).toEqual([
    [['output-mark', 'livebolt', 'think'], 'Notes · In background · real-time answers'],
    [['output-mark', 'livebolt', 'parked', 'closing'], 'Review · Real-time parked · closes soon'],
    [['output-mark', 'mutespk'], 'Docs · Muted'],
  ]);
  wrapper.unmount();
});

it('says what the open conversation asks, stays visible at rest, and marks any other one that is stuck', () => {
  const { question, permission } = waits();
  const wrapper = mount(Companion, { props: { draggable: true, agents: [
    { name: 'a1', label: 'Retries', voice: 'lux', active: true, asks: question },
    { name: 'a2', label: 'Release', voice: 'eve', asks: permission, waiting: 3 },
    { name: 'a3', label: 'Docs', voice: 'rex', asks: question, muted: true },
  ] } });

  expect(wrapper.get('.companion-header.persistent .companion-state.queued').text()).toBe('Asks you');
  expect(wrapper.get('.thread .ask').text()).toBe('Where should the retry queue live?');
  expect(wrapper.text()).not.toContain('Start talking');
  expect(wrapper.findAll('.head').map(head => [head.get('.waiting').text(), head.attributes('aria-label')])).toEqual([
    ['?', 'Retries · Asks you: Where should the retry queue live? (SQLite file / Redis / In memory)'],
    ['?', 'Release · Needs your permission: Bash · git push origin retry-queue'],
    ['?', 'Docs · Muted · Asks you: Where should the retry queue live? (SQLite file / Redis / In memory)'],
  ]);
  wrapper.unmount();
});
