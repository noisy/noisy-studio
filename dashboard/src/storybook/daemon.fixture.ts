/** Storybook-only daemon. Never sends network requests or plays real audio. */
import type { Character, ConversationHotkeyResult, DaemonStatus, ListeningMode, SettingsPatch, Utterance } from '../types';
import type { DiagnosticChecks, ProvidersInfo } from '../api/client';
export type Scenario = 'long-tool' | 'interrupted-turn' | 'permission-required' | 'no-microphone' | 'shutdown-pending' | 'shutdown-refused' | 'handover' | 'conversation' | 'recording' | 'speaking' | 'queued' | 'muted' | 'offline' | 'error' | 'settings-pending' | 'settings-failed' | 'switch-pending' | 'switch-failed' | 'empty' | 'setup' | 'shutdown' | 'long' | 'no-tabs' | 'local-speech';
let taskSnapshot: import('../components/task-progress/types').TaskSnapshot = {threads:{},error:null};
let scenario: Scenario = 'conversation';
let status: DaemonStatus;
let messages: Utterance[] = [];
let character: Character;
let providers: ProvidersInfo | null;
const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));
export function setProviderFixture(info: ProvidersInfo | null) { providers=clone(info); }
export function resetScenario(next: Scenario, statusOverrides: Partial<DaemonStatus> = {}) {
  taskSnapshot = {threads:{},error:null};
  scenario = next;
  providers = {active:{tts:'grok',stt:'grok'},catalog:[{name:'grok',label:'Grok (xAI)',kind:'cloud-api',directions:['tts','stt'],streaming:{tts:true,stt:true},ready:true,fields:[]},{name:'local',label:'On this device',kind:'local',directions:['tts','stt'],streaming:{tts:false,stt:false},ready:true,fields:[]}]};
  const now = Date.now() / 1000;
  status = {
    listening:true, muted:next === 'muted', voice_muted:next === 'muted', api_key_set:next !== 'setup', voice_ready:next !== 'setup', api_key_hint:'demo-only',
    stt_latency_ms:410, tts_latency_ms:820, recording:next === 'recording', claude_speaking:next === 'speaking', playing_utterance_id:next === 'speaking' ? 4 : 0,
    speaking_agents:next === 'speaking' ? ['codex'] : [], queued:next === 'queued' ? 2 : 0,
    session_cost_usd:{user:.0214,claude:.1187}, usage:{stt_seconds:764,tts_chars:18432}, credits_usd:4.21,
    mode:'batch',tts_mode:'live',recognition_live_available:next !== 'local-speech',speech_live_available:next !== 'local-speech',recognition_mode:next === 'local-speech' ? 'batch' : undefined,speech_output_mode:next === 'local-speech' ? 'batch' : undefined,end_silence_ms:1500,default_speed:1.2,keyterms:['merge request','Kubernetes'],mic_sensitivity:50,smart_turn:.7,smart_turn_mode:'soft',detection_mode:'ptt',ptt_held:false,
    input_device:'',hotkeys:{configured:true,permission:'granted',armed:true,bindings:{hold:'F8',toggle:'F15',scratch:'escape',tab1:'F1',tab2:'F2'},stored:{hold:'F8',toggle:'F15',scratch:'escape',tab1:'F1',tab2:'F2'},problems:{}},dictation:{permission:'granted',active:false},activity:{},language:'en',
    agents:next === 'no-tabs' ? {} : {codex:1,claude:2,docs:3}, agent_labels:next === 'no-tabs' ? {} : {codex:next === 'long' ? 'codex / investigate-checkout-performance-and-retry-handling' : 'Codex',claude:'Code review',docs:'Documentation'},
    agent_voices:{codex:'lux',claude:'eve',docs:'rex'},active_agent:next === 'no-tabs' ? null : 'codex',muted_agents:[], queued_by_agent:{claude:2},
    version:'2.17.0',latest_version:'2.17.0', shutdown_at:next.startsWith('shutdown') ? now+180 : undefined,
    agents_meta:next === 'no-tabs' ? {} : {codex:{label:'Codex',online:true,activated_at:1,offline_since:null},claude:{label:'Code review',online:true,activated_at:2,offline_since:null},docs:{label:'Documentation',online:false,activated_at:3,offline_since:now-60}}
  };
  // A tool run under the activity cap still reads as working; an Esc-interrupted
  // turn (no Stop hook, so the daemon never clears it) is past the cap.
  if (next === 'long-tool') status.activity.codex = { text: 'Running the full test suite', at: now - 300 };
  if (next === 'interrupted-turn') status.activity.codex = { text: 'Running the full test suite', at: now - 900 };
  if (next.startsWith('settings-')) status.realtime_available = true;
  if (next === 'no-microphone') status.attention = ['no_microphone'];
  if (next === 'permission-required') {
    status.hotkeys!.permission = 'missing';
    status.dictation!.permission = 'missing';
    status.attention = ['input_monitoring_missing', 'accessibility_missing'];
  }
  if (next === 'handover') {
    status.turn = { state: 'handover', playback_active: true, owner: 'codex' };
    status.ptt_held = true;
    status.listening = false;
    status.claude_speaking = true;
    status.speaking_agents = ['codex'];
    status.playing_utterance_id = 4;
  }
  Object.assign(status, statusOverrides);
  if(next === 'long') status.agents_meta!.codex.label=status.agent_labels.codex;
  character={humor:40,honesty:100,verbosity:20,talkative:40,voice:'lux',speed:1.1};
  status.agent_characters ??= Object.fromEntries(Object.entries(status.agent_voices ?? {}).map(([name, voice]) => [name, {...character, voice}]));
  const texts=[
    'How is the payment retries work going?',
    'The backoff logic is ready. I found one edge case: queued events could disappear during a redeploy. I’m checking that path now.',
    'Keep those events in the queue, and add a test for the redeploy case.',
    'Done. Events now survive a redeploy, and the new test covers the retry path. The dashboard also shows how many events are waiting.'
  ];
  if(next === 'long') texts[3] = ('The event remains queued until the consumer confirms delivery. '+ 'https://example.test/reports/'+ 'long-path-without-breaks-'.repeat(12)+'\n').repeat(8);
  messages=next === 'empty' || next === 'setup' || next === 'no-tabs' ? [] : texts.map((text,i)=>({id:i+1,role:i%2 ? 'claude' : 'user',text,status:i%2 ? 'played' : 'delivered to Codex',voice:i%2 ? 'lux' : undefined,detail:i%2 ? 'Speech · 0.8s' : 'Transcribed · 0.4s',cost_usd:.001,agent:'codex',started_at:now-180+i*30,updated_at:now-180+i*30,committed_at:now-180+i*30}));
  if(next === 'recording') messages.push({id:5,role:'user',text:'Great. Next, let’s look at the slow dashboard query…',status:'recording...',detail:'Capturing your voice',cost_usd:0,agent:'codex',started_at:now,updated_at:now,committed_at:0});
  if(next === 'speaking' || next === 'handover') messages[3].status='speaking...';
  if(next === 'queued' || next === 'muted') messages.filter(m=>m.role==='claude').forEach(m=>m.status='unheard');
  localStorage.setItem('noisy-studio.audio-cues', JSON.stringify({enabled:false,recordingHum:false,cues:{}}));
}
export async function getStatus() { if(scenario==='offline') throw new Error('Simulated offline'); return clone(status); }
// Browser previews cannot request native macOS permissions.
export async function requestHotkeyPermission() { return clone(status.hotkeys); }
export async function requestDictationPermission() { return clone(status.dictation); }
export async function getUtterances() { return clone(messages); }
export async function getCharacter() { return clone(character); }
export async function getEvents(sinceSeq=0) { return scenario==='error' && sinceSeq < 1 ? [{seq:1,ts:Date.now()/1000,kind:'tts_error',detail:'Voice service unavailable. Retry playback when the connection returns.'}] : []; }
export async function reportWarning() {}
export async function setMuted(muted:boolean) { await checkStorage(); status.muted=muted; }
export async function setVoiceMuted(muted:boolean) { await checkStorage(); status.voice_muted=muted; }
async function checkStorage() {
  if (scenario === 'settings-pending' || scenario === 'shutdown-pending') await new Promise(resolve => setTimeout(resolve, 2200));
  if (scenario === 'settings-failed' || scenario === 'shutdown-refused') throw Object.assign(new Error('Storage unavailable'), {status:503});
}
export async function setMode(mode:'batch'|'live') { await checkStorage(); status.mode=mode; }
export async function setSettings(patch:SettingsPatch) {
  await checkStorage();
  const {hotkeys, ...fields} = patch;
  Object.assign(status,fields);
  if (hotkeys && status.hotkeys) Object.assign(status.hotkeys.stored!, hotkeys);
  return patch;
}
export async function setCharacter({agent, ...patch}: Partial<Character> & {agent?: string}) {
  await checkStorage();
  const current = status.agent_characters?.[agent ?? ""] ?? character;
  return clone(Object.assign(current, patch));
}
export async function setAgentMuted(agent:string,muted:boolean) { await checkStorage(); status.muted_agents=muted ? [...status.muted_agents!,agent] : status.muted_agents!.filter(a=>a!==agent); }
export async function setAgentPinned(agent:string,pinned:boolean) {
  await checkStorage();
  if(pinned && status.muted_agents!.includes(agent)) throw Object.assign(new Error('POST /pin-agent → HTTP 409'),{status:409});
  status.pinned_agents=[...(status.pinned_agents ?? []).filter(a=>a!==agent),...(pinned ? [agent] : [])]; applyListeningMode(status.listening_mode ?? 'adhd'); }
// The daemon's rule, mirrored. Focus: every conversation but the mic's is
// silenced. Pinned: every one that is neither pinned nor the mic's. A hand
// mute is silent in every mode.
export async function setListeningMode(mode:ListeningMode) { await checkStorage(); applyListeningMode(mode); }
function applyListeningMode(mode:ListeningMode) {
  const muted=status.muted_agents ?? [], pinned=status.pinned_agents ?? [];
  const heard=(a:string)=>!muted.includes(a) && (mode==='adhd' || a===status.active_agent || (mode==='pinned' && pinned.includes(a)));
  status.listening_mode=mode; status.silenced_agents=[...new Set([...Object.keys(status.agents),...muted])].filter(a=>!heard(a)).sort(); }
export async function setRealtime(agent:string,on:boolean) {
  await checkStorage();
  const sessions={...(status.realtime_sessions ?? {})};
  if(on){ Object.values(sessions).forEach(s=>{s.state='parked';}); sessions[agent]={agent,state:'live',context_tokens:4000,context_limit_tokens:128000,minutes:0,cost_usd:0,closing_in:null}; }
  else delete sessions[agent];
  status.realtime_sessions=sessions; status.realtime_agent=on ? agent : Object.values(sessions).find(s=>s.state==='live')?.agent ?? '';
}
export async function keepRealtime(agent:string) { const s=status.realtime_sessions?.[agent]; if(s) s.closing_in=null; }
export async function forgetRealtimeContext(agent:string, id:string) { const s=status.realtime_sessions?.[agent]; if(s) s.context_parts=(s.context_parts ?? []).filter(part=>part.id!==id); }
// Answers like the daemon: the conversation now active (TaskReview checks it).
export async function setActiveAgent(name:string) {
  if (scenario === 'switch-pending') await new Promise(resolve => setTimeout(resolve, 3000));
  if (scenario === 'switch-failed') throw new Error('Switch failed');
  status.active_agent=name; if(status.listening_mode) applyListeningMode(status.listening_mode); return status.active_agent; }
export async function dismissAgent(name:string) { delete status.agents[name]; delete status.agent_labels[name]; }
export async function setConversationHotkey(conversation:string, chord:string|null): Promise<ConversationHotkeyResult> { const meta=status.agents_meta?.[conversation]; if(meta) meta.talk_key=chord||null; return {conversation, talk_key:chord||null, moved_from:null, problem:null}; }
export async function snoozeAgent(name:string, until:number|null) { if(until!==null) await dismissAgent(name); }
export async function restoreAgent(name:string) { const settled=status.settled_agents; if(settled){ settled.items=settled.items.filter(item=>item.name!==name); settled.total=Math.max(0,settled.total-1); } }
export async function reorderAgents(names:string[]) { names.forEach((name,i)=>{status.agents_meta![name].manual_pos=i;}); }
export async function setPtt(held:boolean) { await checkStorage(); status.ptt_held=held; status.recording=held; }
// Like the daemon: the card stays in the log, cancelled (recording, transcribing or awaiting, #27).
export async function cancelTranscript(id:number) { messages=messages.map(m=>m.id===id?{...m,status:'cancelled by you',status_code:'cancelled',status_coded_text:'cancelled by you'}:m); }
export async function sendConversationMessage(agent:string, text:string) { const now=Date.now()/1000, id=Math.max(0,...messages.map(m=>m.id))+1; messages.push({id,role:'user',text,status:'delivered to Codex',detail:'Typed',cost_usd:0,agent,started_at:now,updated_at:now,committed_at:now}); return {utterance_id:id}; }
export async function speakText(_text:string,id:number) { await checkStorage(); status.playing_utterance_id=id; status.claude_speaking=true; status.speaking_agents=['codex']; }
export async function stopPlayback() { status.playing_utterance_id=0; status.claude_speaking=false; status.speaking_agents=[]; }
export const interruptPlayback=stopPlayback;
export async function togglePlaybackPause() {
  await checkStorage();
  status.playback_paused = !status.playback_paused;
  return {paused: status.playback_paused};
}
export async function skipUnheard() { const parked=messages.filter(m=>m.status==='unheard'); parked.forEach(m=>m.status='skipped — dismissed by you'); return {skipped:parked.length}; }
export async function summarizeUnheard() { const parked=messages.filter(m=>m.status==='unheard'); parked.forEach(m=>m.status='skipped — summarized for you'); return {summarized:parked.length}; }
export async function scheduleShutdown(seconds=300) { await checkStorage(); status.shutdown_at=Date.now()/1000+seconds; return {shutdown_at:status.shutdown_at}; }
export async function cancelShutdown() { await checkStorage(); status.shutdown_at=0; }
export async function postponeShutdown(seconds=60) { await checkStorage(); status.shutdown_at=(status.shutdown_at || Date.now()/1000)+seconds; return {shutdown_at:status.shutdown_at}; }
export async function getDevices() { return [{name:'Studio microphone',default:true},{name:'USB audio interface with a very long descriptive device name',default:false}]; }
const checks:DiagnosticChecks={credentials:{ok:true,ms:80},stt:{ok:true,ms:410},tts:{ok:true,ms:820}};
export async function runDiagnostics() { return clone(checks); }
export async function saveApiKey() { status.api_key_set=true;status.voice_ready=true;return {ok:true,checks:clone(checks)}; }
export async function getProviders():Promise<ProvidersInfo> { if(!providers) throw new Error('Simulated unavailable providers endpoint'); return clone(providers); }
export async function setProviders(patch:{tts?:string;stt?:string;prefetch?:boolean}) {
  if(!providers) throw new Error('Simulated unavailable providers endpoint');
  if ((patch.tts === 'local' || patch.stt === 'local') && providers.downloads?.some(d => d.state !== 'done')) throw new Error('{"error":"Preparing local models. Your current engines remain active; apply again after the download finishes."}');
  if(patch.tts) providers.active.tts=patch.tts;
  if(patch.stt) providers.active.stt=patch.stt;
  if(providers.active.tts==='local') status.voice_ready=true;
  return clone(providers.active);
}
resetScenario('conversation');

import type { SpeechSettingsInfo, SpeechSettingsPatch } from '../api/client';
import { speechFixture } from '../components/speechSettings.fixture';
let speechSettings = speechFixture();
let speechSettingsError: Error | undefined;
export function setSpeechSettingsFixture(value: SpeechSettingsInfo, error?: Error) { speechSettings = clone(value); speechSettingsError=error; }
export async function getSpeechSettings() { if(speechSettingsError) throw speechSettingsError; return clone(speechSettings); }
export async function updateSpeechSettings(patch: SpeechSettingsPatch) {
  const engine = speechSettings.engines.find(e => e.id === patch.choice)!;
  if (patch.operation === 'prepare') { engine.state = 'ready'; engine.detail = 'Model files are on this Mac.'; }
  else { speechSettings.active[engine.direction] = engine.id; engine.bindings = {...patch.bindings}; }
  return clone(speechSettings);
}
export async function previewSpeechVoice() { throw new Error('Storybook has no live provider account. Voice preview errors are shown inline.'); }
export async function previewRecognition() {return {text:'The search should ignore capital letters.',elapsed_ms:640};}

export async function restoreSpeechSettings(_revision:string) { speechSettingsError=undefined; status.voice_ready=true; return getSpeechSettings(); }

export function setTaskProgressFixture(value: import('../components/task-progress/types').TaskSnapshot) { taskSnapshot=clone(value); }
export async function getTaskProgress() { return clone(taskSnapshot); }
export async function reviewTask(agent:string, task_id:string, revision:number, action:'opened'|'approve'|'reject'|'undo') {
  const task=taskSnapshot.threads[agent]?.[task_id];
  if(!task || task.report.revision!==revision)throw new Error('Task changed; reopen the current result.');
  if(action==='approve')task.review_state='approved';
  else if(action==='reject')task.review_state='rejected';
  else if(action==='undo'||!['approved','rejected'].includes(task.review_state))task.review_state='opened';
}
