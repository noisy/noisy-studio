import type { DaemonStatus, InputDevice } from '../types';
export const AUDIO_CONTROL_IDS = ['microphone', 'language', 'turn', 'agent', 'speed', 'recognition', 'cues', 'length', 'silence', 'liveSilence', 'sensitivity', 'smart', 'liveIdle', 'liveDelivery'] as const;
/** Real-time session idle limits offered, minutes (the daemon accepts 1-60). */
export const LIVE_IDLE_MINUTES = [5, 10, 15, 30];
export type AudioControlId = typeof AUDIO_CONTROL_IDS[number];
export type AudioChange = { id: AudioControlId; value: string };
/** Real-time has its own, faster rhythm; zero is offered to be tried out. */
export const REALTIME_END_SILENCE_MS = [0, 200, 300, 500, 700, 1000, 1500, 2000, 3000];
/** Speeds a new conversation can start at (the voice range the daemon accepts). */
export const DEFAULT_SPEEDS = [0.7, 0.8, 0.9, 1, 1.1, 1.2, 1.3, 1.4, 1.5];
export const END_SILENCE_MS = [500, 1000, 1500, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000];
const languages = { '': 'Auto-detect', en: 'English', pl: 'Polski', de: 'Deutsch', es: 'Español', fr: 'Français', 'pt-BR': 'Português (BR)', it: 'Italiano', ja: '日本語', zh: '中文' };
const choices = (values: Record<string, string>) => Object.entries(values).map(([value, label]) => ({value, label, disabled: false}));
export function audioControls(status: DaemonStatus | null, devices: InputDevice[], cues: boolean) {
  const s = status;
  const modes = (live: boolean | undefined) => [{value:'batch',label:'Batch',disabled:false},{value:'live',label:'Live',disabled:live === false}];
  const microphones = devices.map(d => ({ value: d.value ?? d.name, label: d.name, disabled:false }));
  if (s?.input_device && !microphones.some(d => d.value === s.input_device)) microphones.unshift({value:s.input_device,label:s.input_device,disabled:false});
  return [
    {id:'microphone',label:'Microphone',help:'Choose the input device. The list refreshes when opened.',value:s?.input_device ?? '',options:[...choices({'':'System default'}),...microphones]},
    {id:'language',label:'Language',help:'Language used for recognition and synthesis.',value:s?.language ?? '',options:choices(languages)},
    {id:'turn',label:'Turn detection',help:'Speak naturally or hold a button to talk.',value:s?.detection_mode ?? 'auto',options:choices({auto:'Auto',ptt:'Push to talk'}),buttons:true},
    {id:'agent',label:'Agent speech',help:'Play the complete reply or stream audio as it arrives.',value:s?.speech_output_mode ?? s?.tts_mode ?? 'batch',options:modes(s?.speech_live_available),buttons:true},
    {id:'speed',label:'Default speed',help:'The speed a new conversation starts at. Each keeps its own afterwards - change one in its Character.',value:String(s?.default_speed ?? 1.2),options:DEFAULT_SPEEDS.map(x=>({value:String(x),label:`${x.toFixed(1)}×`,disabled:false}))},
    {id:'recognition',label:'Your speech',help:'Transcribe after your turn or while you speak.',value:s?.recognition_mode ?? s?.mode ?? 'batch',options:modes(s?.recognition_live_available),buttons:true},
    {id:'cues',label:'Sound cues',help:'Play short sounds for conversation events.',value:cues ? 'on':'off',options:choices({on:'On',off:'Off'}),buttons:true},
    {id:'length',label:'Maximum voice message length',help:'Finish and send a recording at this limit, in Auto or Push to talk mode.',value:String(s?.max_utterance_ms ?? 600000),options:[1,3,5,10,15,30,60].map(minutes=>({value:String(minutes*60000),label:`${minutes} min`,disabled:false}))},
    {id:'silence',label:'End silence',help:'Pause before your turn ends in Auto mode. At least 0.5s: shorter cut speech into single words.',value:String(s?.end_silence_ms ?? 2000),options:END_SILENCE_MS.map(ms=>({value:String(ms),label:`${ms/1000}s`,disabled:false})),notice:s?.detection_mode === 'ptt' ? 'Applies only when Turn detection is Auto.' : ''},
    {id:'liveSilence',label:'Real-time end silence',help:'Pause before your turn ends in a real-time session - its own, faster rhythm. Zero is allowed, to try out: it may answer at every breath.',value:String(s?.realtime_end_silence_ms ?? 500),options:REALTIME_END_SILENCE_MS.map(ms=>({value:String(ms),label:`${ms/1000}s`,disabled:false}))},
    {id:'sensitivity',label:'Sensitivity',help:'Lower values require a clearer voice in noisy rooms.',value:String(s?.mic_sensitivity ?? 50),options:choices({0:'Min',25:'Low',50:'Mid',75:'High',100:'Max'})},
    {id:'liveIdle',label:'Real-time closes after',help:'An unused real-time session closes after this long - each open one bills. A soft chime plays a minute before; using it starts the time over.',value:String(s?.realtime_idle_minutes ?? 10),options:LIVE_IDLE_MINUTES.map(minutes=>({value:String(minutes),label:`${minutes} min unused`,disabled:false}))},
    {id:'liveDelivery',label:'Real-time talk to the reasoning model',help:'Off: it hears only what the real-time model forwards. At pauses: it also reads the live talk in batches and speaks up only to correct - a reasoning turn per pause.',value:s?.realtime_delivery ?? 'off',options:choices({off:'Off',pauses:'At pauses'}),buttons:true},
    {id:'smart',label:'Smart turn',help:'Allow the recognition engine to detect a completed turn in Auto mode.',value:String(s?.smart_turn ?? 0),options:choices({0:'Off','0.5':'0.5','0.7':'0.7','0.9':'0.9'}),disabled:s?.detection_mode === 'ptt'},
  ].map(c=>({...c,id:c.id as AudioControlId}));
}
