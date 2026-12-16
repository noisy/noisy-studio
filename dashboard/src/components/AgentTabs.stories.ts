import type { Meta, StoryObj } from "@storybook/vue3";
import { changedPins } from "../pinned";
import { h, ref } from "vue";
import AgentTabs from "./AgentTabs.vue";
import HudPanel from "./HudPanel.vue";
import { projectArgs, SETTLED_AGENTS } from "../storybook/agentTabs.fixture";
import { waits } from "../storybook/waitingForUser.fixture";
import "../styles/dashboard.css";
import ThemeScope from "./ThemeScope.vue";
import { presetById } from "../theme/presets";

const CLASSIC = presetById("classic")!.values;

const meta: Meta<typeof AgentTabs> = {
  component: AgentTabs,
  title: "Dashboard/AgentTabs",
};
export default meta;

/** Old daemons and saved sessions may still send path-shaped labels (#107). */
export const UnsafeSavedNames: StoryObj<typeof AgentTabs> = {
  args: {
    agents: {
      "session-1": "/private/example/session-1",
      "session-2": "Release review",
      "session-3": "C:\\projects\\session-3",
    },
    active: "session-2", viewed: "session-2", speaking: [],
  },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};

/** The canonical tab-state matrix, rendered by the REAL component.
 *
 *  Rows: is this the selected row (highlighted, and here also the mic
 *  recipient: green bar in the inset) or a background one. Columns: the single
 *  status glyph, option-B priority ladder: MUTE by hand (with or without a
 *  waiting count) > SPEAKING (green equalizer) > ASKS (amber "?": stuck until
 *  you answer in its own window; its second line says on what under every
 *  glyph) > WAIT count (amber) > HEARD
 *  (Focus: the lit speaker on the row you hear, violet while it works) >
 *  WORKING (violet) > idle (empty slot). WORK+3 shows the count outranking work, SPEAK+3 the
 *  count hidden while it speaks. FOCUS QUIET is a row Focus leaves out: a
 *  quiet title and its amber count, never red (its selected cell is viewed,
 *  not the mic's). ENDED shows the greyed row of a session
 *  that ended (it lives in Settled, opened here; hover offers Restore). Every
 *  live row offers Settle (beside its key cap) on hover/focus, the mic's too - settling the
 *  mic's row hands the mic to the next conversation. Liveness comes from
 *  the daemon's conversation registry, not heartbeats.
 */
export const StateMatrix: StoryObj<typeof AgentTabs> = {
  render: () => {
    const COLUMNS = [
      { key: "idle", label: "IDLE" },
      { key: "wait", label: "WAIT 3" },
      { key: "asks", label: "ASKS" },
      { key: "asks3", label: "ASKS + 3" },
      { key: "working", label: "WORKING" },
      { key: "work3", label: "WORK + 3" },
      { key: "speaking", label: "SPEAKING" },
      { key: "speak3", label: "SPEAK + 3" },
      { key: "speakasks", label: "SPEAK + ASKS" },
      { key: "muted", label: "MUTED" },
      { key: "mute3", label: "MUTE + 3" },
      { key: "muteasks", label: "MUTE + ASKS" },
      { key: "heard", label: "FOCUS HEARD" },
      { key: "heardwork", label: "HEARD + WORKING" },
      { key: "quiet", label: "FOCUS QUIET" },
      { key: "quiet3", label: "QUIET + 3" },
      { key: "live", label: "LIVE (GROK)" },
      { key: "livework", label: "LIVE + WORKING" },
      { key: "liveparked", label: "LIVE PARKED" },
      { key: "liveclosing", label: "LIVE CLOSING" },
      { key: "offline", label: "ENDED" },
    ] as const;
    const ROWS = [
      { key: "sel", label: "SELECTED", selected: true },
      { key: "bg", label: "BACKGROUND", selected: false },
    ] as const;

    const cell = (row: (typeof ROWS)[number], col: (typeof COLUMNS)[number]) => {
      // Not ending in the label: an id-shaped label reads as "New conversation".
      const name = `${row.key}-${col.key}-cell`;
      const label = col.label.toLowerCase().replace(" + 3", "").replace(" (grok)", "").replace("focus ", "");
      // The row you hear has the mic in both rows; a quiet one never has it.
      const mic = col.key.startsWith("heard") || (row.selected && !col.key.startsWith("quiet"));
      return h(AgentTabs, {
        agents: { [name]: label },
        meta: {
          [name]: {
            label,
            online: col.key !== "offline",
            activated_at: 1,
            offline_since: col.key === "offline" ? 100 : null,
          },
        },
        active: mic ? name : null,
        viewed: row.selected ? name : null,
        speaking: col.key.startsWith("speak") ? [name] : [],
        thinking: col.key.startsWith("work") || col.key === "livework" || col.key === "heardwork" ? [name] : [],
        live: col.key === "live" || col.key === "livework" ? name : "",
        parkedLive: col.key === "liveparked" || col.key === "liveclosing" ? [name] : [],
        closingLive: col.key === "liveclosing" ? [name] : [],
        muted: col.key.startsWith("mute") ? [name] : [],
        silenced: col.key.startsWith("mute") || col.key.startsWith("quiet") ? [name] : [],
        heard: col.key.startsWith("heard") ? [name] : [],
        queued: ["wait", "work3", "speak3", "mute3", "quiet3", "asks3"].includes(col.key) ? { [name]: 3 } : {},
        asks: col.key.includes("asks") ? { [name]: waits().question } : {},
        settledOpen: true,
      });
    };

    const head =
      "font: 700 9px monospace; letter-spacing: 0.18em; color: #5d7f96; padding: 4px;";
    return () =>
      h(
        "div",
        {
          style:
            "display: grid; grid-template-columns: 100px repeat(21, 150px); gap: 10px 12px; align-items: end; background: #04101a; padding: 20px; justify-content: start;",
        },
        [
          h("div"),
          ...COLUMNS.map((c) => h("div", { style: head }, c.label)),
          ...ROWS.flatMap((row) => [
            h("div", { style: head }, row.label),
            ...COLUMNS.map((col) => h("div", cell(row, col))),
          ]),
        ],
      );
  },
};

/** Focus (2026-12-15): you hear only the mic's conversation, and that is the
 *  row that is marked - the lit cyan speaker beside its green edge. The rows
 *  Focus leaves out stay plain: a quieter title and their amber count of
 *  messages waiting, nothing red, because nobody muted them. Only a mute
 *  set by hand is red (mobile TestFlight here), in Focus as in ADHD. */
export const Focus: StoryObj<typeof AgentTabs> = {
  args: (() => {
    const base = projectArgs(false);
    const listed = Object.keys(base.agents).filter((id) => base.meta[id].online);
    return {
      ...base,
      speaking: [], queued: { bucky: 2, release: 1, qa: 3, mobile: 4 },
      muted: ["mobile"],
      silenced: listed.filter((id) => id !== base.active),
      heard: [base.active], listening: "focus",
    };
  })(),
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};

/** Three agents are stuck until you act in their own windows: a question, a
 *  plan to approve and a permission prompt. Each row keeps its size: the
 *  amber second line takes the place of the branch, the time since it asked
 *  is at the right edge, and the full text is in the tooltip. The folded
 *  project keeps its asking row in sight. */
export const WaitingForYou: StoryObj<typeof AgentTabs> = {
  args: (() => {
    const base = projectArgs(false);
    const { question, plan, permission } = waits(base.now);
    return { ...base, asks: { bugs: question, release: plan, mobile: permission, bucky: { ...question, since: base.now - 30 } }, foldedProjects: ["bucky"], thinking: [], activity: {} };
  })(),
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};

/** The list in the dashboard's left column, beside the conversation frame,
 *  with the production layout styles. Click a row to move the microphone. */
export const ListBesideWindow: StoryObj<typeof AgentTabs> = {
  render: () => ({
    components: { AgentTabs, HudPanel },
    setup() {
      const active = ref('codex');
      const agents = { codex: 'Codex', review: 'Code review', docs: 'Documentation' };
      return { active, agents };
    },
    template: `<main class="hud" style="height:420px;min-height:0;padding:24px">
      <div class="cols" style="--left-column-width:268px">
        <div class="col-left"><AgentTabs class="convo-list" :agents="agents" :active="active" :viewed="active" :speaking="[]" @select="active = $event" /></div>
        <div class="col-mid">
          <HudPanel class="convo-panel" style="min-height:220px">
            <p>Switch conversations to move the microphone recipient.</p>
          </HudPanel>
        </div>
      </div>
    </main>`,
  }),
};

/** The list grouped by project, as the daemon derives it from each
 *  session's repository (worktrees fold into the main repo). Projects keep
 *  their order whatever their conversations do; the amber number in a
 *  project heading counts the messages waiting for you there. Working is the
 *  violet glyph on a row, not a place. Ended sessions fold into Settled.
 *
 *  Layout: every heading and row sits on one lead | text | meta grid, so
 *  badges, glyphs and the Settled chevron share a column and every count and
 *  wait time ends on the same right edge (see Lab/ConversationListDesign). */
/** Hover a row to see its talk key and Settle, as one cluster over the
 *  row's right end; right-click it to capture its own talk key (any chord).
 *  Idle rows have an empty status slot. */
export const Projects: StoryObj<typeof AgentTabs> = {
  args: projectArgs(false),
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};
export const ProjectsSettledOpen: StoryObj<typeof AgentTabs> = {
  args: projectArgs(true),
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};
/** An ended session you are looking at (or that still has messages for
 *  you) stays in its project: a folded Settled never hides it. While you
 *  look at it its title is muted, not faded: faded text would not read on
 *  the selected surface. */
export const EndedButViewed: StoryObj<typeof AgentTabs> = {
  args: { ...projectArgs(false), viewed: 'i152', queued: { bucky: 2, release: 1, cta: 1 } },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};
/** "✓ Settle", shown on hover or keyboard focus beside the key cap: plain
 *  text in the wait time's own font and slot (title line, right edge), which
 *  it replaces while shown - the tooltip keeps the wait time; nothing else
 *  moves. Muted at rest, cyan when pointed at. Here the mic row is focused.
 *  Settled rows offer "Restore" the same way. */
export const SettleOnFocus: StoryObj<typeof AgentTabs> = {
  args: projectArgs(true),
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
  play: async ({ canvasElement }) => {
    canvasElement.querySelector<HTMLElement>('button.tab.mic .settle')?.focus();
  },
};
/** Settled, opened: the ended sessions and the conversations you settled
 *  (one snoozed, with its wake time on the second line), newest first. The heading counts all of them; the daemon sends only the
 *  newest settled ones, so the rest is "+N older". Every Settled row offers
 *  Restore (focused here), which puts it back in its project - an ended one
 *  as an ended row. A settled row opens only once restored. */
export const SettledWithRestore: StoryObj<typeof AgentTabs> = {
  args: { ...projectArgs(true), settledAgents: SETTLED_AGENTS },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
  play: async ({ canvasElement }) => {
    canvasElement.querySelector<HTMLElement>('button.tab.hidden .settle')?.focus();
  },
};
/** The clock beside Settle opens the snooze menu: 1, 3 or 6 hours,
 *  Tomorrow or Next week (09:00 local), each with the time it comes back.
 *  Snoozing settles the conversation; it returns to its project at that
 *  time, or earlier when its session speaks. In Settled, a snoozed row says
 *  "snoozed until ..." (see SettledWithRestore). */
export const SnoozeMenuOpen: StoryObj<typeof AgentTabs> = {
  args: projectArgs(false),
  decorators: [() => ({ template: '<div style="width:268px;padding-bottom:180px"><story /></div>' })],
  play: async ({ canvasElement }) => {
    canvasElement.querySelector<HTMLElement>('button.tab.mic .snooze')?.click();
  },
};
/** A folded project (click its heading; drag still moves it): the heading
 *  sums up what waits there - the amber count beside the name, and in the
 *  meta column how long its longest-waiting row has waited, in the rows'
 *  own format. Here "bucky" is folded with 2 messages waiting for 4m. */
export const FoldedProjectWaiting: StoryObj<typeof AgentTabs> = {
  args: { ...projectArgs(false), foldedProjects: ['bucky'] },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};
/** What waits for you keeps its amber under any accent: the same folded project on Classic
 *  with a blue and with a magenta accent of yours. The counts and the minutes mean "waiting",
 *  so the accent you pick never recolours them (it used to: --amber is the accent's legacy
 *  alias). */
export const WaitingKeepsItsColor: StoryObj<typeof AgentTabs> = {
  args: { ...projectArgs(false), foldedProjects: ['bucky'] },
  decorators: [() => ({
    components: { ThemeScope },
    setup: () => ({ accents: ['#8fb8ff', '#ff6ec7'].map((accent) => ({ ...CLASSIC, you: { ...CLASSIC.you, accent } })) }),
    template: '<div style="display:flex;gap:24px"><ThemeScope v-for="v in accents" :key="v.you.accent" :theme="v" style="width:268px"><story /></ThemeScope></div>',
  })],
};
/** A folded project never hides what needs you: the mic row (dashboard)
 *  and the speaking row (QA docs) stay under the folded "noisy-studio"
 *  heading, as would the row you are looking at; the rest fold away, and
 *  the heading still sums up the waiting messages (1, for 2h). */
export const FoldedProjectKeepsMic: StoryObj<typeof AgentTabs> = {
  args: { ...projectArgs(false), foldedProjects: ['noisy-studio'] },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};
/** The viewed row (highlighted surface) is not the mic row (green bar in
 *  the inset): the two marks never fight, and either can sit on any row. */
export const ViewedIsNotMic: StoryObj<typeof AgentTabs> = {
  args: { ...projectArgs(false), viewed: 'bugs' },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};
/** The narrowest column (220px) and a wide one (560px): titles and branches
 *  truncate, counts and wait times keep the right edge. */
export const Narrow: StoryObj<typeof AgentTabs> = {
  args: projectArgs(false),
  decorators: [() => ({ template: '<div style="width:220px"><story /></div>' })],
};
export const Wide: StoryObj<typeof AgentTabs> = {
  args: projectArgs(false),
  decorators: [() => ({ template: '<div style="width:560px"><story /></div>' })],
};

/** Repositories a thread entered, from the daemon's `repos` (2026-12-03).
 *  The project stays where the thread started; the row tells where it works.
 *  The project's own repository shows its branch only, any other is named.
 *  Two styles, a setting (Settings > Appearance > Repositories), kept side
 *  by side to be tried on real work. */
const REPOS: Record<string, { repo: string; branch: string | null; current: boolean }[]> = {
  dash: [{ repo: 'noisy-studio', branch: 'main', current: true }],
  bugs: [
    { repo: 'noisy-studio', branch: 'fix/hold-release', current: false },
    { repo: 'noisy-mobile', branch: 'main', current: true },
  ],
  bucky: [
    { repo: 'bucky', branch: 'feat/voice-tiles', current: false },
    { repo: 'api-service', branch: 'ABC-123/payments-api', current: true },
    { repo: 'notes', branch: 'main', current: false },
  ],
  // Back in a plain folder: in none of them now, so the row only counts them.
  qa: [
    { repo: 'noisy-studio', branch: 'docs/qa', current: false },
    { repo: 'website', branch: 'main', current: false },
  ],
};
const withRepos = () => {
  const args = projectArgs(false);
  return { ...args, meta: Object.fromEntries(Object.entries(args.meta).map(([id, row]) => [id, { ...row, repos: REPOS[id] ?? (row.branch ? [{ repo: row.project, branch: row.branch, current: true }] : []) }])) };
};
/** On hover (the default): every row keeps its 48px; the row names the
 *  repository the thread is in now, "+N" counts the others, and hovering
 *  opens the full list, one per line, under the row's own tooltip text,
 *  which it replaces (here: Bucky, hovered). A thread in none of them right
 *  now (QA docs) shows only how many - never a branch it is not on. Settled
 *  rows keep "project · branch". */
export const ReposOnHover: StoryObj<typeof AgentTabs> = {
  args: { ...withRepos(), repoListStyle: 'hover' },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
  play: async ({ canvasElement }) => {
    const row = [...canvasElement.querySelectorAll<HTMLElement>('button.tab')].find((el) => el.textContent?.includes('Bucky'));
    row?.dispatchEvent(new MouseEvent('mouseenter'));
  },
};
/** One per line: each repository on its own line, the current one brighter;
 *  a row grows by 18px for each further repository (an experiment against
 *  the one-row-height rule). */
export const ReposOnePerLine: StoryObj<typeof AgentTabs> = {
  args: { ...withRepos(), repoListStyle: 'lines' },
  decorators: [() => ({ template: '<div style="width:268px"><story /></div>' })],
};

export const WaitingWhileWorking: StoryObj<typeof AgentTabs> = {
  args: {
    agents: { a1: "Notes", a2: "Review" }, active: "a1", viewed: "a1",
    speaking: [], heard: ["a1"], listening: "focus", silenced: ["a2"], thinking: ["a1", "a2"], queued: { a1: 2, a2: 3 },
  },
};

// Pinned mode on the realistic list: Bucky and release 3.0.0 are pinned, the
// mic is on the dashboard thread, mobile TestFlight is muted by hand. The
// story answers like the daemon: pin, unpin and open a row, and who is heard
// follows (heard = pinned + the mic's; the rest wait; a hand mute stays red).
const pinnedList = (start: { pinned?: string[]; active?: string; width?: number; settledOpen?: boolean } = {}) => ({
  components: { AgentTabs },
  setup() {
    const base = projectArgs(!!start.settledOpen);
    const listed = Object.keys(base.agents).filter((id) => base.meta[id].online);
    const muted = ["mobile"];
    const pinned = ref(start.pinned ?? ["bucky", "release"]);
    const active = ref(start.active ?? "dash");
    const args = () => {
      const heard = [...pinned.value, active.value].filter((id) => !muted.includes(id));
      return {
        ...base, speaking: [], queued: { qa: 2, bugs: 1, mobile: 4 }, muted, listening: "pinned" as const,
        active: active.value, viewed: active.value, pinned: pinned.value, heard,
        silenced: listed.filter((id) => !heard.includes(id)),
      };
    };
    const onPin = (id: string, before?: string | null) => { if (!muted.includes(id)) pinned.value = changedPins(pinned.value, id, true, before); };
    const onUnpin = (id: string) => { pinned.value = pinned.value.filter((kept) => kept !== id); };
    return { args, onPin, onUnpin, active, width: start.width ?? 268 };
  },
  template: `<div :style="{ width: width + 'px' }"><AgentTabs v-bind="args()" @pin="onPin" @unpin="onUnpin" @select="active = $event" /></div>`,
});

/** Pinned (2026-12-15): the conversations you hear wherever the mic is sit
 *  in a section on top, in pin order, each naming its project (the badge on
 *  its second line). They and the mic's row wear the lit speaker; the rest
 *  stay plain with their amber count. Hover a row for Pin / Unpin, or drag a
 *  row onto the section to pin it and back onto a project to unpin it. A
 *  hand-muted row (mobile TestFlight) stays red and cannot be pinned. */
export const Pinned: StoryObj<typeof AgentTabs> = { render: () => pinnedList() };

/** Pinned mode with nobody pinned: the section says how to pin, and is the
 *  place to drop a row. You still hear the mic's conversation. */
export const PinnedEmpty: StoryObj<typeof AgentTabs> = { render: () => pinnedList({ pinned: [] }) };

/** You opened a conversation that is not pinned (Bug fixing): the mic
 *  followed, so it is heard - via the mic - and stays in its project. It is
 *  not pinned by opening it; the row's Pin does that. */
export const PinnedOpenedUnpinned: StoryObj<typeof AgentTabs> = { render: () => pinnedList({ active: "bugs" }) };

/** What a drop does in Pinned mode (the play drops three rows): QA docs on
 *  the section - pinned; mobile TestFlight, muted by hand, on the section -
 *  refused, it stays in its project; Bucky, pinned, on a Settled row -
 *  nothing: Settled is not a project, so it stays pinned. Only a drop on a
 *  project unpins. Settled is open here. */
export const PinnedDropRules: StoryObj<typeof AgentTabs> = {
  render: () => pinnedList({ settledOpen: true }),
  play: async ({ canvasElement }) => {
    const row = (label: string) => [...canvasElement.querySelectorAll<HTMLElement>("button.tab")].find((el) => el.textContent?.includes(label))!;
    const drag = async (from: string, onto: HTMLElement) => {
      row(from).dispatchEvent(new Event("dragstart", { bubbles: true }));
      onto.dispatchEvent(new Event("drop", { bubbles: true, cancelable: true }));
      await new Promise((resolve) => setTimeout(resolve, 30));
    };
    for (let i = 0; i < 50 && !canvasElement.querySelector(".pin-head"); i++) await new Promise((resolve) => setTimeout(resolve, 30));
    await drag("QA docs", canvasElement.querySelector<HTMLElement>(".pin-head")!);
    await drag("mobile TestFlight", canvasElement.querySelector<HTMLElement>(".pin-head")!);
    await drag("Bucky", row("website CTA"));
  },
};

/** Pinned rows in an order of your own: three pinned, then the last one is
 *  dragged onto the first and takes its place. Try it by hand too. */
export const PinnedReordered: StoryObj<typeof AgentTabs> = {
  render: () => pinnedList({ pinned: ["bucky", "release", "qa"] }),
  play: async ({ canvasElement }) => {
    const row = (label: string) => [...canvasElement.querySelectorAll<HTMLElement>("button.tab")].find((el) => el.textContent?.includes(label))!;
    for (let i = 0; i < 50 && !canvasElement.querySelector(".pin-head"); i++) await new Promise((resolve) => setTimeout(resolve, 30));
    row("QA docs").dispatchEvent(new Event("dragstart", { bubbles: true }));
    row("Bucky").dispatchEvent(new Event("drop", { bubbles: true, cancelable: true }));
  },
};

/** The narrowest column (220px) in Pinned mode, a pinned row hovered: under
 *  300px (the default 268px too) Pin / Unpin is the pin alone, lit when
 *  pinned, so the title keeps its room. */
export const PinnedNarrow: StoryObj<typeof AgentTabs> = {
  render: () => pinnedList({ width: 220 }),
  play: async ({ canvasElement }) => {
    [...canvasElement.querySelectorAll<HTMLElement>("button.tab")].find((el) => el.textContent?.includes("Bucky"))?.focus();
  },
};
