import type { Meta, StoryObj } from "@storybook/vue3";
import { nextTick, onMounted, ref } from "vue";
import HeaderVoiceControls from "./HeaderVoiceControls.vue";
import type { DaemonStatus, ListeningMode } from "../types";

const meta: Meta<typeof HeaderVoiceControls> = {
  title: "Dashboard/HeaderVoiceControls",
  component: HeaderVoiceControls,
};
export default meta;

// The mic button carries the global talk hotkey (here the toggle, F15).
const HOTKEYS = { configured: true, permission: "granted", armed: true, bindings: { toggle: "F15" }, stored: { toggle: "F15" } } as DaemonStatus["hotkeys"];
const status = (patch: Partial<DaemonStatus>) => ({ detection_mode: "auto", muted: false, ptt_held: false, voice_muted: false, hotkeys: HOTKEYS, ...patch }) as DaemonStatus;
const STATES: { caption: string; status: DaemonStatus; offline?: boolean; micPending?: boolean }[] = [
  { caption: "Auto · listening", status: status({}) },
  { caption: "Auto · mic muted + agents muted", status: status({ muted: true, voice_muted: true }) },
  { caption: "Focus · only the conversation you talk to speaks", status: status({ listening_mode: "focus" }) },
  { caption: "Pinned · nothing pinned yet, nobody at the mic (the segment at its narrowest)", status: status({ listening_mode: "pinned" }) },
  { caption: "Push to talk · idle", status: status({ detection_mode: "ptt" }) },
  { caption: "Push to talk · held (on air)", status: status({ detection_mode: "ptt", ptt_held: true }) },
  { caption: "Push to talk · mute left over from Auto (click unmutes)", status: status({ detection_mode: "ptt", muted: true }) },
  { caption: "Real-time · the mic is heard by the session (cyan, not a mute)", status: status({ realtime_agent: "mri" }) },
  { caption: "Real-time · mic muted for the session too", status: status({ realtime_agent: "mri", muted: true }) },
  { caption: "Offline · hold unavailable", status: status({ detection_mode: "ptt" }), offline: true },
  { caption: "Offline · mute and mode changes queue", status: status({}), offline: true },
  { caption: "Muting… · asked, not confirmed - the mic may still hear you (amber, never red)", status: status({}), micPending: true },
  { caption: "Offline · a mute queued until the voice service is back", status: status({}), offline: true, micPending: true },
  { caption: "Unmuting… · still muted until the daemon confirms", status: status({ muted: true }), micPending: false },
  { caption: "No talk hotkey bound (no key cap)", status: status({ hotkeys: { configured: true, permission: "granted", armed: true, bindings: {}, stored: {} } }) },
];

/** Every state of the header's input/output groups, including who you hear
 *  (Focus, Pinned or ADHD). Each button keeps its width across states, so
 *  nothing beside it moves; the Pinned segment alone is as wide as its
 *  content (the Pinned stories below). */
export const StateMatrix: StoryObj = {
  render: () => ({
    components: { HeaderVoiceControls },
    setup: () => ({ STATES }),
    template: `<div style="display:grid;gap:14px;padding:20px;background:var(--bg0);color:var(--ink);font:13px var(--sans)">
      <div v-for="s in STATES" :key="s.caption">
        <div style="font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:4px">{{ s.caption }}</div>
        <HeaderVoiceControls :status="s.status" :offline="!!s.offline" :level="0.4" :mic-pending="s.micPending ?? null" />
      </div>
    </div>`,
  }),
};

// Pinned mode: five conversations in three projects, as the list shows them.
const PINNED_NAMES: [string, string, string | null][] = [
  ["release", "Release notes", "noisy-studio"], ["limits", "Provider limits", "noisy-studio"], ["docs", "Docs sweep", "website"],
  ["export", "CSV export", "atlas-api"], ["ci", "CI flake hunt", null],
];
const pinnedWorld = (patch: Partial<DaemonStatus>) => status({
  listening_mode: "pinned", active_agent: "release", pinned_agents: ["release", "limits"], muted_agents: [], queued_by_agent: { export: 2 },
  agents: Object.fromEntries(PINNED_NAMES.map(([name], index) => [name, index])), agent_labels: {},
  agents_meta: Object.fromEntries(PINNED_NAMES.map(([name, label, project], index) => [name, { label, online: true, activated_at: index, offline_since: null, project }])),
  ...patch,
});
// A header that answers like the daemon: the mode, pins and unpins apply at once.
const liveHeader = (start: Partial<DaemonStatus>, extra: { badgeSlots?: number; openPicker?: boolean; width?: number } = {}) => ({
  components: { HeaderVoiceControls },
  setup() {
    const world = ref(pinnedWorld(start));
    const root = ref<HTMLElement | null>(null);
    const patch = (next: Partial<DaemonStatus>) => { world.value = { ...world.value, ...next }; };
    const onMode = (mode: ListeningMode) => patch({ listening_mode: mode });
    const onPin = (name: string) => patch({ pinned_agents: [...(world.value.pinned_agents ?? []), name] });
    const onUnpin = (name: string) => patch({ pinned_agents: (world.value.pinned_agents ?? []).filter((kept) => kept !== name) });
    onMounted(async () => {
      await nextTick();
      if (extra.openPicker) root.value?.querySelector<HTMLButtonElement>(".pinadd")?.click();
    });
    return { world, root, onMode, onPin, onUnpin, extra };
  },
  template: `<div ref="root" :style="{ padding: '20px 20px ' + (extra.openPicker ? 240 : 20) + 'px', width: extra.width ? extra.width + 'px' : undefined, boxSizing: 'border-box', background: 'var(--bg0)', color: 'var(--ink)', font: '13px var(--sans)' }">
    <HeaderVoiceControls :status="world" :offline="false" :level="0.4" :badge-slots="extra.badgeSlots" @listening-mode="onMode" @pin="onPin" @unpin="onUnpin" />
  </div>`,
});

/** Pinned: you hear the pinned conversations and the mic's. Their badges, the
 *  "+" and the ✕ on each live inside the middle segment; the mic's wears the
 *  green bar. Click a mode, "+" or a ✕ - the story answers like the daemon. */
export const PinnedMode: StoryObj = { render: () => liveHeader({}) };

/** The mic is on a conversation that is not pinned (you opened it): heard
 *  via the mic, drawn dashed after a hairline. It is not pinned by opening. */
export const PinnedHeardViaMic: StoryObj = { render: () => liveHeader({ active_agent: "ci" }) };

/** "+" opens the conversations that are not pinned. A hand-muted one is
 *  listed in red and cannot be pinned; amber counts are messages waiting. */
export const PinnedPicker: StoryObj = { render: () => liveHeader({ active_agent: "ci", muted_agents: ["docs"] }, { openPicker: true }) };

/** A narrow window: three badge slots, the rest counted in "+N". The mic's
 *  badge is never the one hidden. */
export const PinnedNarrow: StoryObj = {
  render: () => liveHeader({ pinned_agents: ["limits", "docs", "export", "release"], active_agent: "ci" }, { badgeSlots: 3, width: 600 }),
};

const MODE_ROWS: { caption: string; patch: Partial<DaemonStatus> }[] = [
  { caption: "Focus · nothing pinned: a plain segment, as wide as its neighbours", patch: { listening_mode: "focus", pinned_agents: [], active_agent: "ci" } },
  { caption: "Focus · the pins are kept, dimmed and inert (no +, no dashed badge)", patch: { listening_mode: "focus", active_agent: "ci" } },
  { caption: "Pinned · two pinned, the mic on one of them", patch: {} },
  { caption: "Pinned · the mic on a conversation that is not pinned", patch: { active_agent: "ci" } },
  { caption: "Pinned · nothing pinned", patch: { pinned_agents: [], active_agent: "ci" } },
  { caption: "Pinned · a pinned conversation muted by hand (red, silent in every mode)", patch: { muted_agents: ["limits"] } },
  { caption: "Pinned · more pins than slots", patch: { pinned_agents: ["limits", "docs", "export", "ci", "release"] } },
  { caption: "ADHD · the pins are kept, dimmed and inert (no +, no dashed badge)", patch: { listening_mode: "adhd", active_agent: "ci" } },
  { caption: "ADHD · nothing pinned: a plain segment", patch: { listening_mode: "adhd", pinned_agents: [], active_agent: "ci" } },
];

/** The three modes on one set of pins. The middle segment hugs its content,
 *  so Focus and ADHD keep their width and ADHD only slides. */
export const PinnedMatrix: StoryObj = {
  render: () => ({
    components: { HeaderVoiceControls },
    setup: () => ({ rows: MODE_ROWS.map((row) => ({ caption: row.caption, status: pinnedWorld(row.patch) })) }),
    template: `<div style="display:grid;gap:14px;padding:20px;background:var(--bg0);color:var(--ink);font:13px var(--sans)">
      <div v-for="row in rows" :key="row.caption">
        <div style="font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:4px">{{ row.caption }}</div>
        <HeaderVoiceControls :status="row.status" :offline="false" :level="0.4" />
      </div>
    </div>`,
  }),
};
