<script setup lang="ts">
import { foldedProjectSummary, groupAgents, moveProject, moveWithinProject, rowsKeptInFoldedProject, settledRows } from "./agentOrder";
import type { ListeningMode, SettledAgent, SettledAgents, WaitingForUser } from "../types";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { agentIndicator, agentState, agentStatus, askNote, focusNote, type AgentState } from "../agentState";
import { pinDropPlace } from "../pinned";
import { waitLine } from "../waitingForUser";
import { conversationLabel } from "../conversationLabel";
import { chordLabel, projectHue, waitLabel } from "./tabDetails";
import { useKeyCapture } from "../composables/useKeyCapture";
import SnoozeMenu from "./SnoozeMenu.vue";
import { useRepoListStyle, type RepoListStyle } from "../composables/useRepoListStyle";
import { wakeLabel } from "./snoozeTimes";

// A repository (one worktree) the thread entered, with its branch now.
export interface RepoEntry {
  repo: string;
  branch: string | null;
  current: boolean; // the one the thread is in now
}

export interface AgentMeta {
  label: string;
  online: boolean;
  activated_at: number;
  offline_since: number | null;
  manual_pos?: number | null;
  shortcut?: number | null; // the Tab N hotkey that reaches it (daemon-numbered)
  talk_key?: string | null; // its own global talk key, which replaces the Tab N one
  project?: string | null; // where the session started: its repository (or folder), kept
  branch?: string | null; // the current repository's branch
  repos?: RepoEntry[] | null; // every repository it entered, first seen first; absent from older daemons
  waiting_since?: number | null; // epoch s; set while it is your move
  kept?: boolean; // ended, restored from Settled: stays in its project
}

const props = withDefaults(
  defineProps<{
    agents: Record<string, string>; // id -> human label (legacy daemons)
    meta?: Record<string, AgentMeta> | null; // id -> tab metadata (#11)
    active: string | null; // the agent receiving transcripts
    viewed: string | null; // the tab being displayed
    speaking: string[]; // agents currently playing audio
    thinking?: string[]; // agents currently working (live activity line)
    activity?: Record<string, string>; // live activity text per agent
    queued?: Record<string, number>; // waiting messages per agent
    asks?: Record<string, WaitingForUser>; // stuck until you act in their own window, and on what
    muted?: string[]; // muted by hand (muted_agents): the red glyph, in every mode
    silenced?: string[]; // every conversation you do not hear now (silenced_agents); not muted by hand = only quiet
    heard?: string[]; // the conversations a mode picks out: Focus - the mic's; Pinned - the pinned and the mic's; empty in ADHD or with every agent muted
    pinned?: string[]; // the pinned conversations, oldest pin first (kept in every mode)
    listening?: ListeningMode; // who you hear; "pinned" shows the Pinned section
    live?: string; // the conversation whose real-time session hears the mic ("" none): its reasoning model works in the background
    parkedLive?: string[]; // conversations whose real-time session waits parked (the mic is elsewhere)
    closingLive?: string[]; // real-time sessions in their last minute before closing unused
    settledOpen?: boolean; // initial Settled state; omit for the remembered one
    foldedProjects?: (string | null)[]; // initially folded projects; omit for the remembered ones
    now?: number; // epoch s; omit to use the row clock (stories/tests pin it)
    tabKeys?: Record<number, string>; // Tab N hotkey -> its chord ("F16"), shown on the row
    // Give a conversation its own talk key ("" clears); resolves to the
    // daemon's refusal text, or null when it took the key.
    setTalkKey?: (name: string, chord: string) => Promise<string | null>;
    // Settled (hidden) conversations, newest first, capped, with the total.
    settledAgents?: SettledAgents | null;
    // How rows show their repositories; omit for the reader's setting.
    repoListStyle?: RepoListStyle;
  }>(),
  { thinking: () => [], activity: () => ({}), queued: () => ({}), asks: () => ({}), muted: () => [], silenced: () => [], heard: () => [], pinned: () => [], listening: "adhd", live: "", parkedLive: () => [], closingLive: () => [], meta: null, settledOpen: undefined, foldedProjects: undefined, settledAgents: null },
);

// Geometry knobs. Every heading and row sits on ONE grid - lead | text |
// meta - so badge, status glyph and chevron share a column, every text
// starts at the same x, and every count and wait time ends on the same
// right edge, at any column width. One row height for every state, so
// nothing shifts. Vertical rhythm in steps of 4px.
const GRID = {
  padX: 8, // row inset; the mic edge lives inside it
  lead: 16, // badge / status glyph / chevron column
  gap: 8, // between columns
  meta: 32, // right column: wait time on rows, counts on headings
  row: 48, // two-line row, every state
  repoLine: 18, // each further repository line in the "lines" style (15px line + 3px gap)
  head: 24, // project and Settled headings
  groupGap: 16, // space above a heading: a heading sits closer to its rows than to the group above
};
// The hover cluster's Pin / Unpin spells its word only where the title keeps
// room beside it; a narrower column shows the pin alone (its tooltip says it).
const PIN_WORD_FROM_PX = 300;
const navEl = ref<HTMLElement | null>(null);
const navWidth = ref(Number.POSITIVE_INFINITY);
// The list is not in the DOM before the first conversation arrives (v-if),
// so the observer follows the element, not the mount.
let navObserver: ResizeObserver | undefined;
watch(navEl, (el) => {
  navObserver?.disconnect();
  navObserver = undefined;
  if (!el) { navWidth.value = Number.POSITIVE_INFINITY; return; }
  if (typeof ResizeObserver === "undefined") return;
  navObserver = new ResizeObserver(([entry]) => { navWidth.value = entry.contentRect.width; });
  navObserver.observe(el);
}, { flush: "post", immediate: true });
onBeforeUnmount(() => navObserver?.disconnect());
const gridVars = Object.fromEntries(Object.entries(GRID).map(([key, px]) => [`--${key}`, `${px}px`]));
// Waiting times are shown in whole minutes; a coarse clock is enough.
const CLOCK_TICK_MS = 30_000;
const clock = ref(Date.now() / 1000);
const clockTimer = setInterval(() => { clock.value = Date.now() / 1000; }, CLOCK_TICK_MS);
onBeforeUnmount(() => clearInterval(clockTimer));
// The row shows the real key (F16), falling back to "Tab N" when unbound.
const keyCap = (shortcut: number | null | undefined) => (shortcut ? chordLabel(props.tabKeys?.[shortcut]) || `Tab ${shortcut}` : "");
// A row's key: its own talk key, else its positional Tab N key.
const rowKey = (tab: Tab) =>
  chordLabel(tab.hidden ? tab.hidden.talk_key : props.meta?.[tab.name]?.talk_key) || keyCap(props.meta?.[tab.name]?.shortcut);
const waited = (name: string) => waitLabel(props.asks[name]?.since ?? props.meta?.[name]?.waiting_since, props.now ?? clock.value);

const emit = defineEmits<{
  select: [name: string];
  settle: [name: string]; // hide it from the list (the daemon's /dismiss-agent)
  restore: [name: string]; // bring a Settled one back to its project (/restore-agent)
  snooze: [name: string, until: number]; // settle it until `until` (epoch s), then it comes back
  reorder: [names: string[]];
  pin: [name: string, before?: string | null]; // hear it in Pinned mode (/pin-agent), in front of `before` (null: last); kept in every mode
  unpin: [name: string];
}>();

// Settled folds, closed by default; the reader's choice is remembered per
// browser.
const SETTLED_OPEN_KEY = "noisy.tabs.settledOpen";
function storedSettledOpen(): boolean {
  try { return localStorage.getItem(SETTLED_OPEN_KEY) === "1"; } catch { return false; }
}
const settledShown = ref(props.settledOpen ?? storedSettledOpen());
function toggleSettled() {
  settledShown.value = !settledShown.value;
  try { localStorage.setItem(SETTLED_OPEN_KEY, settledShown.value ? "1" : "0"); } catch { /* session only */ }
}

// `hidden`: a settled conversation, no longer in the agents table - the
// daemon's settled_agents entry carries what its row shows.
// A project folds on a click on its heading, remembered per browser per
// project ("" stands for "No project").
const FOLDED_PROJECTS_KEY = "noisy.tabs.foldedProjects";
const projectId = (project: string | null) => project ?? "";
function storedFoldedProjects(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(FOLDED_PROJECTS_KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter((id): id is string => typeof id === "string") : [];
  } catch { return []; }
}
const foldedProjects = ref(new Set(props.foldedProjects?.map(projectId) ?? storedFoldedProjects()));
function toggleProject(project: string | null) {
  const folded = new Set(foldedProjects.value);
  if (!folded.delete(projectId(project))) folded.add(projectId(project));
  foldedProjects.value = folded;
  try { localStorage.setItem(FOLDED_PROJECTS_KEY, JSON.stringify([...folded])); } catch { /* session only */ }
}

// `pinnedRow`: shown in the Pinned section (Pinned mode), out of its project.
interface Tab extends AgentState { name: string; label: string; indicator: ReturnType<typeof agentIndicator>; settled: boolean; hidden: SettledAgent | null; pinnedRow: boolean }
type Item =
  | { kind: "tab"; key: string; tab: Tab }
  | { kind: "pinned"; key: string }
  | { kind: "pin-hint"; key: string }
  | { kind: "project"; key: string; project: string | null; waiting: number; folded: boolean; waitingSince: number | null }
  | { kind: "settled"; key: string; count: number }
  | { kind: "older"; key: string; count: number };

// Grouping and ordering live in agentOrder.ts, next to the order the
// widget uses, so the two rules cannot drift apart unnoticed.
const groups = computed(() =>
  groupAgents(Object.keys(props.agents), props.meta ?? {}, {
    speaking: props.speaking, queued: props.queued,
    keepInSight: [props.viewed, props.active],
  }),
);
const tabOf = (name: string, settled: boolean, hidden: SettledAgent | null = null, pinnedRow = false): Tab => {
  const state = agentState(name, props, hidden ? !hidden.ended : props.meta?.[name]?.online, !!hidden);
  return {
    name, settled, hidden, pinnedRow, ...state, indicator: agentIndicator(state),
    label: conversationLabel(hidden?.label ?? props.meta?.[name]?.label ?? props.agents[name], name),
  };
};
// Settled: the ended sessions and the settled conversations, newest first.
const settled = computed(() => settledRows(groups.value.settled, props.meta ?? {}, props.settledAgents));
// A daemon that knows no projects (legacy, or no repository at all) gets the
// plain list: a lone "No project" heading would say nothing.
const showProjectHeads = computed(() => groups.value.projects.some((group) => group.project !== null));
// Pinned mode: the pinned conversations sit in a section of their own above
// the projects (each row names its project), in pin order. Only listed rows
// move there: an ended one stays in Settled. Other modes keep the pins and
// show no section - the header's badges say who is pinned.
const pinnedMode = computed(() => props.listening === "pinned");
const pinnedRows = computed(() => {
  if (!pinnedMode.value) return [];
  const listed = new Set(groups.value.projects.flatMap((group) => group.names));
  return props.pinned.filter((name) => listed.has(name));
});
const tabCount = computed(() => Object.keys(props.agents).length + settled.value.total);
const items = computed<Item[]>(() => {
  const { rows: settledList, total, older } = settled.value;
  const upTop = new Set(pinnedRows.value);
  return [
    ...(pinnedMode.value
      ? [
          { kind: "pinned", key: "h-pinned" } as Item,
          ...pinnedRows.value.map((name): Item => ({ kind: "tab", key: name, tab: tabOf(name, false, null, true) })),
          ...(pinnedRows.value.length ? [] : [{ kind: "pin-hint", key: "pin-hint" } as Item]),
        ]
      : []),
    ...groups.value.projects.flatMap((group): Item[] => {
      const names = group.names.filter((name) => !upTop.has(name));
      if (!names.length) return []; // every row of it is up in Pinned
      // What waits for you in a project: its queued messages, in amber; a
      // folded one also says since when the longest-waiting row has waited.
      const summary = foldedProjectSummary(names, props.meta ?? {}, props.queued);
      const folded = showProjectHeads.value && foldedProjects.value.has(projectId(group.project));
      const shown = folded ? rowsKeptInFoldedProject(names, { speaking: props.speaking, keepInSight: [props.viewed, props.active, ...Object.keys(props.asks)] }) : names;
      return [
        ...(showProjectHeads.value
          ? [{ kind: "project", key: `p-${group.project ?? ""}`, project: group.project, folded, ...summary } as Item]
          : []),
        ...shown.map((name): Item => ({ kind: "tab", key: name, tab: tabOf(name, false) })),
      ];
    }),
    ...(total ? [{ kind: "settled", key: "h-settled", count: total } as Item] : []),
    ...(settledShown.value
      ? [
          ...settledList.map((row): Item => ({ kind: "tab", key: row.name, tab: tabOf(row.name, true, row.hidden) })),
          ...(older ? [{ kind: "older", key: "settled-older", count: older } as Item] : []),
        ]
      : []),
  ];
});
const isPinnedItem = (item: Item) => item.kind === "pinned" || item.kind === "pin-hint" || (item.kind === "tab" && item.tab.pinnedRow);
const sections = computed(() => {
  const lit = items.value.filter(isPinnedItem);
  return [...(lit.length ? [{ lit: true, items: lit }] : []), { lit: false, items: items.value.filter((item) => !isPinnedItem(item)) }];
});
// Settled and Pinned rows sit outside their project, so their second line
// names it (a Pinned row also wears the project's badge).
const whereLine = (tab: Tab) => {
  const where = tab.hidden ?? props.meta?.[tab.name];
  return (tab.settled || tab.pinnedRow ? [where?.project, where?.branch] : [where?.branch]).filter(Boolean).join(" · ");
};
const pinnedWhere = (tab: Tab) => [props.meta?.[tab.name]?.project, repoSummary(tab) ?? props.meta?.[tab.name]?.branch].filter(Boolean).join(" · ");
// A snoozed row says when it comes back, ahead of where it runs.
const nowSeconds = () => props.now ?? Date.now() / 1000;
const snoozedText = (tab: Tab) =>
  tab.hidden?.snoozed_until ? `snoozed until ${wakeLabel(tab.hidden.snoozed_until, new Date(nowSeconds() * 1000))}` : "";
// What it is stuck on takes the place of where it runs: the row keeps its size.
const askText = (tab: Tab) => (tab.asks ? waitLine(tab.asks) : "");
const secondLine = (tab: Tab) => askText(tab) || [snoozedText(tab), tab.pinnedRow ? pinnedWhere(tab) : repoSummary(tab) ?? whereLine(tab)].filter(Boolean).join(" · ");

// Repositories the thread entered (listed rows only; an older daemon sends
// none and the row keeps its plain branch line). Two styles, a setting:
// "hover" names the current one on the row and lists all in a hover card,
// "lines" puts each on its own line and the row grows with them.
const { repoListStyle: storedRepoStyle } = useRepoListStyle();
const repoStyle = computed(() => props.repoListStyle ?? storedRepoStyle.value);
// Settled rows keep their "project · branch" line: they sit outside their project.
const reposOf = (tab: Tab): RepoEntry[] | null => (tab.settled || tab.hidden ? null : props.meta?.[tab.name]?.repos ?? null);
// The project's own repository needs only its branch; any other is named.
const repoText = (tab: Tab, repo: RepoEntry) =>
  repo.repo === props.meta?.[tab.name]?.project ? repo.branch ?? repo.repo : [repo.repo, repo.branch].filter(Boolean).join(" · ");
// Not in any of them right now (back in a plain folder, or not yet known
// after a restart): the row says how many, never a branch it is not on.
function repoSummary(tab: Tab): string | null {
  const repos = reposOf(tab);
  if (!repos) return null;
  const current = repos.find((repo) => repo.current);
  if (current) return repoText(tab, current);
  return repos.length ? `${repos.length} ${repos.length === 1 ? "repository" : "repositories"}` : "";
}
// "+N": the repositories the row does not name (hover style only).
const moreRepos = (tab: Tab) => {
  const repos = reposOf(tab);
  return repoStyle.value === "hover" && !tab.asks && repos?.some((repo) => repo.current) ? repos.length - 1 : 0;
};
// The card opens wherever the row leaves some of them unnamed.
const cardWorthy = (tab: Tab) => {
  const repos = reposOf(tab) ?? [];
  return repoStyle.value === "hover" && (repos.length > 1 || (repos.length === 1 && !repos[0].current));
};
const repoLines = (tab: Tab) => {
  const repos = reposOf(tab);
  // A Pinned row keeps one line: it names its project there.
  return repoStyle.value === "lines" && repos && repos.length > 1 && !snoozedText(tab) && !tab.pinnedRow
    ? repos.map((repo, index) => (tab.asks && index === 0
        ? { text: askText(tab), current: false, ask: true }
        : { text: repoText(tab, repo), current: repo.current, ask: false }))
    : null;
};
const rowStyle = (tab: Tab) => {
  const lines = repoLines(tab)?.length ?? 0;
  return lines > 1 ? { height: `${GRID.row + (lines - 1) * GRID.repoLine}px` } : undefined;
};
// The hover card: the full list, one per line, under the row (above it near
// the bottom of the window). It replaces the row's native tooltip meanwhile,
// so its first line carries the tooltip's text (status, wait time).
const REPO_CARD_CHROME_PX = 52; // status line + title + padding
const repoCard = ref<{ name: string; x: number; y: number } | null>(null);
function showRepoCard(tab: Tab, event: MouseEvent) {
  if (!cardWorthy(tab)) return;
  const row = (event.currentTarget as HTMLElement).getBoundingClientRect();
  const nav = (event.currentTarget as HTMLElement).closest("nav")!.getBoundingClientRect();
  const height = REPO_CARD_CHROME_PX + (reposOf(tab)?.length ?? 0) * GRID.repoLine;
  const below = row.bottom + height + 4 <= window.innerHeight;
  repoCard.value = {
    name: tab.name,
    x: row.left - nav.left + GRID.padX + GRID.lead + GRID.gap,
    y: (below ? row.bottom + 2 : row.top - height - 2) - nav.top,
  };
}
const cardStatus = computed(() => (repoCard.value ? rowTitle(tabOf(repoCard.value.name, false)) : ""));
const cardRepos = computed(() => {
  const card = repoCard.value;
  const repos = card && reposOf(tabOf(card.name, false));
  return card && repos ? repos.map((repo) => ({ text: repoText(tabOf(card.name, false), repo), current: repo.current })) : [];
});
// A settled (hidden) conversation is not in the list the daemon serves, so
// it cannot be opened: Restore brings it back first.
function onRowClick(tab: Tab) {
  if (!tab.hidden) emit("select", tab.name);
}
// The row's one hover action: Settle a listed row, Restore a Settled one.
function rowAction(tab: Tab) {
  if (tab.settled) emit("restore", tab.name);
  else emit("settle", tab.name);
}
const statusText = (tab: Tab) =>
  tab.hidden?.snoozed_until ? "Snoozed" : tab.hidden && tab.online ? "Settled" : agentStatus(tab);
// The hover actions cover the wait time, so the tooltip carries it.
const rowTitle = (tab: Tab) => [
  tab.label, tab.name === props.active ? "Receiving your speech" : "", statusText(tab), askNote(tab), focusNote(tab),
  props.activity[tab.name] ?? "", waited(tab.name) ? `Waiting for you ${waited(tab.name)}` : "",
].filter(Boolean).join(" · ");

// Drag & drop within a project only: a project is where the session runs,
// not a choice. Settled rows do not drag (their order is when they ended).
const dragging = ref<string | null>(null);
// A project heading drags its whole project (onto another heading).
const draggingProject = ref<{ project: string | null } | null>(null);
// A heading both folds (click) and drags (the whole project). Browsers do
// not click after a drag, but some send one right after the drop; a click
// this soon after a drag ended belongs to the drag.
const CLICK_AFTER_DRAG_MS = 150;
let projectDragEndedAt = 0;
function endProjectDrag() {
  draggingProject.value = null;
  projectDragEndedAt = Date.now();
}
function onProjectClick(project: string | null) {
  if (Date.now() - projectDragEndedAt > CLICK_AFTER_DRAG_MS) toggleProject(project);
}
// Pin and unpin. The hover action works in every mode (a pin made in Focus
// or ADHD is kept for later). A hand-muted conversation cannot be pinned:
// its action says why, and unpinning stays possible.
const pinRefused = (tab: Tab) => tab.muted && !tab.pinned;
const pinTitle = (tab: Tab) => {
  if (pinRefused(tab)) return "Muted by hand: silent in every mode. Unmute it to pin";
  if (tab.pinned) return tab.name === props.active ? "Unpin: still heard while the mic is here" : "Unpin: in Pinned mode it waits again";
  return pinnedMode.value ? "Pin: keep hearing it, wherever the mic is" : "Pin: heard in Pinned mode, wherever the mic is";
};
function togglePin(tab: Tab) {
  if (pinRefused(tab)) return;
  if (tab.pinned) emit("unpin", tab.name);
  else emit("pin", tab.name);
}
// Drag (Pinned mode): a row dropped on the Pinned section is pinned, on a
// pinned row it takes that place - so pinned rows are put in order the way the
// rows of a project are; a pinned row dropped anywhere on the projects is
// unpinned.
const pinDrop = ref(false);
function onPinDrop(target?: string) {
  const name = dragging.value;
  dragging.value = null;
  pinDrop.value = false;
  // A hand-muted row is not pinned by a drop either (its Pin says why).
  if (!name || name === target || (props.muted.includes(name) && !props.pinned.includes(name))) return;
  if (target) emit("pin", name, pinDropPlace(pinnedRows.value, name, target));
  else if (!props.pinned.includes(name)) emit("pin", name);
}
function onPinDragOver(event: DragEvent) {
  event.preventDefault();
  pinDrop.value = !!dragging.value && !props.pinned.includes(dragging.value); // putting in order changes nothing about the section
}
function onPinDragLeave(event: DragEvent) {
  if (!(event.currentTarget as HTMLElement).contains(event.relatedTarget as Node | null)) pinDrop.value = false;
}
function unpinDragged(): boolean {
  const name = dragging.value;
  if (!name || !pinnedMode.value || !props.pinned.includes(name)) return false;
  dragging.value = null;
  emit("unpin", name);
  return true;
}
function onProjectDrop(target: string | null) {
  if (unpinDragged()) return;
  const from = draggingProject.value;
  draggingProject.value = null;
  if (!from) return;
  const order = moveProject(Object.keys(props.agents), props.meta ?? {}, from.project, target);
  if (order) emit("reorder", order);
}
function onDrop(target: Tab) {
  if (target.pinnedRow) return onPinDrop(target.name);
  // Settled is not a project: a drop there changes nothing, pinned or not.
  if (target.settled) { dragging.value = null; return; }
  if (unpinDragged()) return;
  const name = dragging.value;
  dragging.value = null;
  if (!name || target.settled) return;
  const order = moveWithinProject(Object.keys(props.agents), props.meta ?? {}, name, target.name);
  if (order) emit("reorder", order);
}

// Right-click a row: give it its own global talk key, captured the same
// way Settings captures hotkeys (press the chord; Delete clears).
const keyMenu = ref<{ name: string; x: number; y: number; problem: string | null } | null>(null);
function openKeyMenu(name: string, event: MouseEvent) {
  const nav = (event.currentTarget as HTMLElement).closest("nav")!.getBoundingClientRect();
  keyMenu.value = { name, x: event.clientX - nav.left, y: event.clientY - nav.top, problem: null };
}
function closeKeyMenu() {
  capture.stop();
  keyMenu.value = null;
}
async function applyTalkKey(name: string, chord: string) {
  const problem = (await props.setTalkKey?.(name, chord)) ?? null;
  if (problem && keyMenu.value?.name === name) keyMenu.value = { ...keyMenu.value, problem };
  else if (!problem) keyMenu.value = null;
}
// The clock opens the snooze menu, right-aligned under the pointer so it
// stays inside the column.
const SNOOZE_MENU_PX = 180;
const snoozeMenu = ref<{ name: string; x: number; y: number; now: number } | null>(null);
function openSnoozeMenu(name: string, event: MouseEvent | KeyboardEvent) {
  const target = event.currentTarget as HTMLElement;
  const nav = target.closest("nav")!.getBoundingClientRect();
  const anchor = target.getBoundingClientRect();
  snoozeMenu.value = {
    name,
    x: Math.max(0, Math.min(anchor.right - nav.left, nav.width) - SNOOZE_MENU_PX),
    y: anchor.bottom - nav.top + 4,
    now: nowSeconds(),
  };
}
function pickSnooze(until: number) {
  if (snoozeMenu.value) emit("snooze", snoozeMenu.value.name, until);
  snoozeMenu.value = null;
}
const capture = useKeyCapture((name, result) => {
  if (result.kind === "chord") void applyTalkKey(name, result.chord);
  else if (result.kind === "clear") void applyTalkKey(name, "");
});
</script>

<template>
  <nav v-if="tabCount" ref="navEl" class="tabs" :class="{ 'pin-icon-only': navWidth < PIN_WORD_FROM_PX }" aria-label="Conversations" :style="gridVars">
    <!-- Two parts: the lit Pinned section (Pinned mode), then everything else,
         which adds no box of its own. The whole Pinned section is a drop target. -->
    <div
      v-for="section in sections" :key="section.lit ? 'pinned' : 'rest'" :class="section.lit ? ['pin-section', { drop: pinDrop }] : 'rest'"
      @dragover="section.lit && onPinDragOver($event)" @dragleave="section.lit && onPinDragLeave($event)" @drop="section.lit && ($event.preventDefault(), onPinDrop())"
    >
    <template v-for="item in section.items" :key="item.key">
      <!-- A project heading: badge, name + fold chevron, and how many
           messages wait for you there (amber, in the meta column). Click it
           to fold the project; folded, the count moves beside the name and
           the meta column shows how long the longest-waiting row has waited
           (the rows' own format). Drag it onto another heading to move the
           whole project. -->
      <!-- Pinned mode: the conversations you hear wherever the mic is, in
           pin order, above the projects. Drop a row here to pin it. -->
      <div
        v-if="item.kind === 'pinned'" class="head pin-head"
        title="Pinned: you hear these, and the conversation the mic is on. Drag the rows to put them in order"
      >
        <span class="lead"><svg class="pin-glyph" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.2 1.6h3.6l-.5 3.1 1.8 1.9H2.9l1.8-1.9zM6 6.6v3.8" /></svg></span>
        <span class="project-name clip">Pinned</span>
      </div>
      <p v-else-if="item.kind === 'pin-hint'" class="pin-hint">Nobody pinned. Drag a conversation here, or use Pin on its row.</p>
      <div
        v-else-if="item.kind === 'project'" class="head project-head" :class="{ unknown: !item.project, dragging: draggingProject?.project === item.project, folded: item.folded }"
        role="button" tabindex="0" :aria-expanded="!item.folded" draggable="true"
        :title="`Click to ${item.folded ? 'unfold' : 'fold'} · drag onto another project to move it`"
        @click="onProjectClick(item.project)" @keydown.enter.prevent="toggleProject(item.project)" @keydown.space.prevent="toggleProject(item.project)"
        @dragstart="draggingProject = { project: item.project }" @dragend="endProjectDrag"
        @dragover.prevent @drop.prevent="onProjectDrop(item.project)"
      >
        <span class="lead"><span class="badge" :style="item.project ? { '--hue': projectHue(item.project) } : undefined" aria-hidden="true">{{ item.project ? item.project.charAt(0).toUpperCase() : '?' }}</span></span>
        <span class="project-title">
          <span class="project-name clip">{{ item.project ?? 'No project' }}</span>
          <span class="chev" :class="{ open: !item.folded }" aria-hidden="true">▸</span>
          <span v-if="item.folded && item.waiting" class="project-waiting" :title="`${item.waiting} waiting for you`">{{ item.waiting }}</span>
        </span>
        <span v-if="item.folded" class="meta folded-wait" :title="item.waitingSince ? `Waiting for you ${waitLabel(item.waitingSince, now ?? clock)}` : undefined">{{ waitLabel(item.waitingSince, now ?? clock) }}</span>
        <span v-else class="meta project-waiting" :title="item.waiting ? `${item.waiting} waiting for you` : undefined">{{ item.waiting || '' }}</span>
      </div>
      <button
        v-else-if="item.kind === 'settled'"
        type="button" class="head section toggle" :aria-expanded="settledShown" @click="toggleSettled"
      ><span class="lead chev" :class="{ open: settledShown }" aria-hidden="true">▸</span> <span class="project-name">Settled</span> <b class="meta">{{ item.count }}</b></button>
      <!-- The daemon sends the newest settled conversations only. -->
      <p v-else-if="item.kind === 'older'" class="older">+{{ item.count }} older</p>
      <button
        v-else
        class="tab"
        :draggable="!item.tab.settled"
        :aria-pressed="item.tab.name === viewed"
        :title="repoCard?.name === item.tab.name ? undefined : rowTitle(item.tab)"
        :style="rowStyle(item.tab)"
        :class="{
          viewing: item.tab.name === viewed,
          mic: item.tab.name === active,
          speaking: item.tab.speaking,
          offline: !item.tab.online,
          quiet: item.tab.quiet,
          dragging: item.tab.name === dragging,
          single: !secondLine(item.tab),
          multi: !!repoLines(item.tab),
          hidden: !!item.tab.hidden,
          'pinned-row': item.tab.pinnedRow,
        }"
        @click="onRowClick(item.tab)"
        @mouseenter="showRepoCard(item.tab, $event)"
        @mouseleave="repoCard = null"
        @dragstart="dragging = item.tab.name"
        @dragend="dragging = null"
        @dragover.prevent
        @drop.prevent="onDrop(item.tab)"
        @contextmenu.prevent="!item.tab.settled && openKeyMenu(item.tab.name, $event)"
      >
        <!-- ONE status glyph, fixed slot, priority ladder (option B):
             MUTE by hand (red, with or without a count) > LIVE (cyan bolt: real-time answers,
             the reasoning model works in the background - a mode, not a
             mute; violet while it works; dim when its session is parked;
             amber in its last minute unused) > SPEAKING (green equalizer) >
             ASKS (amber "?": stuck until you answer in its own window, and
             the second line says on what, whatever the glyph) > WAIT count (amber - messages waiting to be heard beat the mere
             "working" pulse) > HEARD (Focus only: the lit speaker on the one
             row you hear; violet while it works, as the bolt) > WORKING
             (violet). A row Focus leaves out is no mute: it falls through to
             its amber count, its title quiet. Idle: an empty slot (a grey
             dot read like a bullet point). The mic needs no glyph: it is
             the green edge. -->
        <span class="lead statusslot">
          <template v-if="item.tab.indicator === 'muted'">
            <span v-if="item.tab.waiting" class="mutecount" :title="`Muted — ${item.tab.waiting} waiting`">{{ item.tab.waiting }}</span>
            <svg v-else class="mutespk" viewBox="0 0 14 14" aria-label="muted">
              <path d="M2 5.2 L5 5.2 L8.2 2.6 L8.2 11.4 L5 8.8 L2 8.8 Z" fill="currentColor" />
              <line x1="10" y1="5" x2="13" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
              <line x1="13" y1="5" x2="10" y2="9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
          </template>
          <svg v-else-if="item.tab.indicator === 'realtime'" class="livebolt"
            :class="{ think: item.tab.working, parked: item.tab.parked, closing: item.tab.closing }"
            viewBox="0 0 14 14" :aria-label="item.tab.live ? 'real-time' : 'real-time parked'">
            <path d="M8.2 1 L3 8 L6.6 8 L5.6 13 L11 5.6 L7.4 5.6 Z" fill="currentColor" />
          </svg>
          <span v-else-if="item.tab.indicator === 'speaking'" class="eq" aria-label="speaking"><i /><i /><i /></span>
          <span v-else-if="item.tab.indicator === 'asks'" class="askmark" role="img" aria-label="waits for your answer">?</span>
          <span v-else-if="item.tab.indicator === 'waiting'" class="waitcount" :title="`${item.tab.waiting} waiting`">{{ item.tab.waiting }}</span>
          <svg v-else-if="item.tab.indicator === 'heard'" class="heard" :class="{ think: item.tab.working }" viewBox="0 0 14 14" aria-label="heard">
            <path d="M1.5 5.2 L4.5 5.2 L7.7 2.6 L7.7 11.4 L4.5 8.8 L1.5 8.8 Z" fill="currentColor" />
            <path d="M9.6 5 Q10.9 7 9.6 9 M11.4 3.4 Q13.6 7 11.4 10.6" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          </svg>
          <span v-else-if="item.tab.indicator === 'working'" class="dot think" title="Working" />
        </span>
        <span class="tab-label">{{ item.tab.label }}</span>
        <span class="meta waited">{{ waited(item.tab.name) }}</span>
        <!-- "lines" style: one line per repository, the current one brighter. -->
        <span v-if="repoLines(item.tab)" class="where lines">
          <span v-for="(line, index) in repoLines(item.tab)" :key="index" class="where-line" :class="{ current: line.current, ask: line.ask }">
            <svg v-if="!line.ask" class="branch-icon" viewBox="0 0 16 16" aria-hidden="true"><circle cx="4.5" cy="3.5" r="1.6" /><circle cx="4.5" cy="12.5" r="1.6" /><circle cx="11.5" cy="5.5" r="1.6" /><path d="M4.5 5.1v5.8M11.5 7.1c0 2.4-2.2 3-5.4 4" /></svg>
            <span class="clip">{{ line.text }}</span>
          </span>
        </span>
        <span v-else-if="item.tab.asks" class="where ask"><span class="clip">{{ askText(item.tab) }}</span></span>
        <span v-else-if="secondLine(item.tab)" class="where">
          <svg v-if="snoozedText(item.tab)" class="branch-icon" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6" /><path d="M8 4.8V8l2.2 1.6" /></svg>
          <span v-else-if="item.tab.pinnedRow && meta?.[item.tab.name]?.project" class="row-badge" :style="{ '--hue': projectHue(meta[item.tab.name].project!) }" aria-hidden="true">{{ meta[item.tab.name].project!.charAt(0).toUpperCase() }}</span>
          <svg v-else class="branch-icon" viewBox="0 0 16 16" aria-hidden="true"><circle cx="4.5" cy="3.5" r="1.6" /><circle cx="4.5" cy="12.5" r="1.6" /><circle cx="11.5" cy="5.5" r="1.6" /><path d="M4.5 5.1v5.8M11.5 7.1c0 2.4-2.2 3-5.4 4" /></svg>
          <span class="clip">{{ secondLine(item.tab) }}</span>
          <span v-if="moreRepos(item.tab)" class="more-repos">+{{ moreRepos(item.tab) }}</span>
        </span>
        <!-- Hover/focus actions, one cluster on the title line, ending on
             the wait time's right edge: the Tab hotkey as a key cap with the
             real chord (the user knows their keys, so it stays hidden at
             rest) and "✓ Settle" - plain text in the wait time's own font,
             which it replaces while hovered. Settle hides
             the conversation, it does not end the session; it comes back
             when its session speaks. Settling the mic's row hands the mic to
             the next one (the daemon decides and says so). On a Settled row
             the same action is Restore: back to its project, an ended one as
             an ended row (there is no Remove: a removed row would only come
             back as a settled one). -->
        <span class="actions">
          <kbd class="shortcut" :class="{ none: !rowKey(item.tab) }" :title="rowKey(item.tab) ? `Hotkey ${rowKey(item.tab)} talks to this conversation · right-click to change` : 'Right-click to give it a talk key'">{{ rowKey(item.tab) }}</kbd>
          <!-- Pin / Unpin: hear it in Pinned mode wherever the mic is. -->
          <span
            v-if="!item.tab.settled" class="pin" :class="{ refused: pinRefused(item.tab), on: item.tab.pinned }" role="button" :aria-label="item.tab.pinned ? 'Unpin' : 'Pin'" tabindex="0" :aria-disabled="pinRefused(item.tab) || undefined" :title="pinTitle(item.tab)"
            @click.stop="togglePin(item.tab)" @keydown.enter.stop.prevent="togglePin(item.tab)" @keydown.space.stop.prevent="togglePin(item.tab)"
          ><svg class="action-icon" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.2 1.6h3.6l-.5 3.1 1.8 1.9H2.9l1.8-1.9zM6 6.6v3.8" /></svg><span class="pin-word">{{ item.tab.pinned ? 'Unpin' : 'Pin' }}</span></span>
          <!-- Snooze: settle it until a chosen time, then it comes back. -->
          <span
            v-if="!item.tab.settled" class="snooze" role="button" tabindex="0" aria-haspopup="menu" title="Snooze: settle it until a set time"
            @click.stop="openSnoozeMenu(item.tab.name, $event)" @keydown.enter.stop.prevent="openSnoozeMenu(item.tab.name, $event)" @keydown.space.stop.prevent="openSnoozeMenu(item.tab.name, $event)"
          ><svg class="action-icon" viewBox="0 0 12 12" aria-hidden="true"><circle cx="6" cy="6" r="4.5" /><path d="M6 3.6V6l1.7 1.1" /></svg></span>
          <span
            class="settle"
            role="button" tabindex="0" @keydown.enter.stop.prevent="rowAction(item.tab)" @keydown.space.stop.prevent="rowAction(item.tab)"
            :title="item.tab.settled ? 'Restore: back to its project' : 'Settle: hide it until its session speaks again'"
            @click.stop="rowAction(item.tab)"
            ><svg class="action-icon" viewBox="0 0 12 12" aria-hidden="true"><path v-if="item.tab.settled" d="M2.5 4.5h5a2.5 2.5 0 0 1 0 5H5M2.5 4.5 4.5 2.5M2.5 4.5l2 2" /><path v-else d="M2.5 6.2 5 8.6l4.5-5" /></svg>{{ item.tab.settled ? 'Restore' : 'Settle' }}</span>
        </span>
      </button>
    </template>
    </div>
    <!-- "hover" style: every repository the thread entered, one per line. -->
    <div v-if="repoCard && cardRepos.length" class="repo-card" role="tooltip" :style="{ left: repoCard.x + 'px', top: repoCard.y + 'px' }">
      <p class="repo-card-status">{{ cardStatus }}</p>
      <p class="keymenu-title">Repositories</p>
      <p v-for="(line, index) in cardRepos" :key="index" class="repo-card-line" :class="{ current: line.current }">
        <svg class="branch-icon" viewBox="0 0 16 16" aria-hidden="true"><circle cx="4.5" cy="3.5" r="1.6" /><circle cx="4.5" cy="12.5" r="1.6" /><circle cx="11.5" cy="5.5" r="1.6" /><path d="M4.5 5.1v5.8M11.5 7.1c0 2.4-2.2 3-5.4 4" /></svg>
        <span class="clip">{{ line.text }}</span>
      </p>
    </div>
    <div v-if="snoozeMenu" class="keymenu-scrim" @click="snoozeMenu = null" @contextmenu.prevent="snoozeMenu = null" @keydown.esc="snoozeMenu = null" />
    <SnoozeMenu
      v-if="snoozeMenu" class="snooze-pop" :style="{ left: snoozeMenu.x + 'px', top: snoozeMenu.y + 'px', width: SNOOZE_MENU_PX + 'px' }" :now="snoozeMenu.now"
      @pick="pickSnooze" @keydown.esc="snoozeMenu = null"
    />
    <div v-if="keyMenu" class="keymenu-scrim" @click="closeKeyMenu" @contextmenu.prevent="closeKeyMenu" />
    <div v-if="keyMenu" class="keymenu" role="menu" aria-label="Talk key" :style="{ left: keyMenu.x + 'px', top: keyMenu.y + 'px' }" >
      <p class="keymenu-title">Talk key</p>
      <button type="button" role="menuitem" class="keymenu-item" @click="capture.start(keyMenu.name)">
        <kbd class="shortcut">{{ capture.capturing.value === keyMenu.name ? "…" : rowKey(tabOf(keyMenu.name, false)) || "none" }}</kbd>
        <span>{{ capture.capturing.value === keyMenu.name ? "Press a key · Delete clears" : "Set a key…" }}</span>
      </button>
      <button v-if="meta?.[keyMenu.name]?.talk_key" type="button" role="menuitem" class="keymenu-item" @click="applyTalkKey(keyMenu.name, '')"><span>Remove its own key</span></button>
      <p v-if="keyMenu.problem" class="keymenu-problem" role="alert">{{ keyMenu.problem }}</p>
    </div>
  </nav>
</template>

<style scoped>
.tabs {
  position:relative; display:flex; flex-direction:column; gap:2px; padding:2px;
  /* Row surfaces are opaque so the hover actions can fade over the text.
     --row-hover is the theme's (its faded text must read on it). */
  --row-selected: var(--surface-hover);
  /* --faint (ended rows, the Settled count) is the theme's: on paper it
     needs more of the muted ink than on graphite to stay readable. */
}

/* The shared grid: lead | text | meta. */
.head, .tab { display:grid; grid-template-columns:var(--lead) minmax(0,1fr) var(--meta); column-gap:var(--gap); padding:0 var(--padX); box-sizing:border-box; width:100%; min-width:0; }
.lead { display:flex; align-items:center; justify-content:center; width:var(--lead); }
.meta { text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }
.clip { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }

/* Headings: quieter than the rows they hold. */
.head { height:var(--head); align-items:center; margin-top:var(--groupGap); font:600 11px/1 var(--sans); letter-spacing:.02em; color:var(--muted); }
.head:first-child { margin-top:2px; }
.badge { width:14px; height:14px; border-radius:4px; font:700 9px/14px var(--sans); letter-spacing:0; text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.unknown .badge { background:var(--surface-hover); color:var(--muted); }
.project-waiting { font-weight:600; color:var(--waiting); }
.section { border:0; border-top:1px solid var(--line); border-radius:0; background:none; text-align:left; cursor:pointer; height:calc(var(--head) + 4px); padding-top:4px; }
.section b { font-weight:600; color:var(--faint); }
.section:hover { color:var(--ink); }
/* Pinned: the section you hear wherever the mic is. Cyan, a picked mode: a
   lit band, so it reads as one thing apart from the projects. */
.rest { display:contents; }
.pin-section + .rest > .head:first-child { margin-top:var(--groupGap); }
.pin-section {
  display:flex; flex-direction:column; gap:2px; margin:0 -1px; padding:0 0 2px; border-radius:8px; /* the rows stay on the list's grid */
  border:1px solid color-mix(in srgb, var(--cyan) 45%, transparent); background:color-mix(in srgb, var(--cyan) 6%, transparent);
}
.pin-section.drop { border-color:var(--cyan); background:color-mix(in srgb, var(--cyan) 14%, transparent); }
.pin-head { color:var(--ink); }
.pin-glyph { width:12px; height:12px; fill:none; stroke:var(--cyan); stroke-width:1.4; stroke-linecap:round; stroke-linejoin:round; }
.pin-hint { margin:0; padding:4px var(--padX) 4px calc(var(--padX) + var(--lead) + var(--gap)); font:11px/16px var(--sans); color:var(--muted); border-radius:6px; }
.row-badge { flex:none; width:12px; height:12px; border-radius:3px; font:700 8px/12px var(--sans); text-align:center; color:#fff; background:hsl(var(--hue, 0) 45% 42%); }
.chev { font-size:10px; transition:transform .12s; }
.chev.open { transform:rotate(90deg); }

/* Rows: two lines, title over where-it-runs. */
.tab { position:relative; flex:none; height:var(--row); grid-template-rows:18px 15px; row-gap:3px; align-content:center; font:13px/18px var(--sans); text-align:left; color:var(--ink); border:0; border-radius:6px; background:transparent; }
.tab.single { grid-template-rows:18px; }
.tab:hover, .tab:focus-within { background:var(--row-hover); }
.tab.viewing { background:var(--row-selected); }
.tab:focus-visible { outline-offset:-2px; }
/* The mic recipient: a short green bar in the row's inset, clear of the
   rounded corners, independent of the selection surface. */
.tab.mic::before { content:""; position:absolute; left:2px; top:12px; bottom:12px; width:3px; border-radius:2px; background:var(--green); }
/* Focus leaves it out: a quieter title, nothing red - nobody muted it, its
   messages only wait. */
.tab.quiet .tab-label { color:var(--muted); }
.tab.offline .tab-label, .tab.offline .where { color:var(--faint); }
/* An ended row you are looking at needs no fading: --faint would not reach
   AA on the selected surface. */
.tab.offline.viewing .tab-label, .tab.offline.viewing .where { color:var(--muted); }
.tab.dragging { opacity:.5; }
.tab.hidden { cursor:default; }
/* "+N older": a quiet line on the text column, under the last Settled row. */
.older { margin:2px 0 0; padding:0 var(--padX) 0 calc(var(--padX) + var(--lead) + var(--gap)); font:11px/20px var(--sans); color:var(--faint); }
.statusslot { grid-row:1; grid-column:1; height:18px; }
.tab-label { grid-row:1; grid-column:2; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.waited { grid-row:1; grid-column:3; font-size:11px; color:var(--waiting); }
.where { grid-row:2; grid-column:2 / 4; display:flex; align-items:center; gap:5px; min-width:0; font:11px/15px var(--mono, monospace); color:var(--muted); }
.tab.multi { grid-template-rows:18px auto; }
.where.lines { flex-direction:column; align-items:stretch; gap:3px; }
.where-line { display:flex; align-items:center; gap:5px; min-width:0; height:15px; }
.where-line.current, .repo-card-line.current { color:var(--ink); }
.more-repos { flex:none; color:var(--faint); }
.repo-card { position:absolute; z-index:10; max-width:280px; padding:6px 8px; background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:8px; box-shadow:0 8px 24px rgba(0,0,0,.35); pointer-events:none; }
.repo-card .keymenu-title { margin:0 0 4px; }
.repo-card-status { margin:0 0 6px; font:11px/15px var(--sans); color:var(--ink); }
.repo-card-line { display:flex; align-items:center; gap:5px; min-width:0; height:15px; margin:0 0 3px; font:11px/15px var(--mono, monospace); color:var(--muted); }
.branch-icon { flex:none; width:11px; height:11px; fill:none; stroke:currentColor; stroke-width:1.4; stroke-linecap:round; }

/* Status glyphs, one slot. */
.dot { width:6px; height:6px; border-radius:50%; }
.dot.think { background:var(--violet); } /* only the dot: the real-time bolt also carries .think and must stay a glyph, not a filled square */
.eq { height:12px; display:flex; gap:2px; align-items:center; }
.eq i { width:2px; height:9px; background:var(--green); animation:eq 1s ease-in-out infinite; }
.eq i:nth-child(2) { height:13px; animation-delay:.2s; }
.waitcount, .mutecount { font:600 11px var(--sans); font-variant-numeric:tabular-nums; }
.waitcount { color:var(--waiting); }
/* Stuck until you act: a filled mark, louder than a count of messages. */
.askmark { width:14px; height:14px; border-radius:50%; background:var(--waiting); color:var(--bg0); font:700 10px/14px var(--sans); text-align:center; }
.where.ask, .where-line.ask { font-family:var(--sans); color:var(--waiting); }
.mutecount, .mutespk { color:var(--red); }
.mutespk { width:13px; height:13px; }
/* Focus: the row you hear - cyan, a picked mode; violet while it works. */
.heard { width:13px; height:13px; color:var(--cyan); }
.heard.think { color:var(--violet); }
/* Live with Grok: cyan = a picked mode, never the red of a mute. */
.livebolt { width:13px; height:13px; color:var(--cyan); }
.livebolt.think { color:var(--violet); }
.livebolt.parked { opacity:.45; }
/* Amber = degraded but working: open, but closing soon unless used. */
.livebolt.closing { color:var(--waiting); opacity:1; }

/* Hover / focus actions: ONE cluster on the title line, laid over its end
   on the z-axis and ending on the wait time's right edge. The wait time
   hides while it shows (the tooltip keeps it). Settle always sits at the
   same x; the key cap reserves its width. */
.actions { grid-row:1; grid-column:2 / 4; justify-self:end; z-index:1; height:18px; display:flex; align-items:center; gap:8px; padding-left:20px; background:linear-gradient(to right, transparent, var(--row-hover) 18px); opacity:0; pointer-events:none; }
.tab.viewing .actions { background:linear-gradient(to right, transparent, var(--row-selected) 18px); }
.tab:hover .actions, .tab:focus-within .actions { opacity:1; pointer-events:auto; }
.tab:hover .waited, .tab:focus-within .waited { visibility:hidden; }
.shortcut { flex:none; min-width:34px; height:18px; padding:0 5px; box-sizing:border-box; font:10px/14px var(--mono, monospace); color:var(--muted); text-align:center; background:var(--panel-solid); border:1px solid var(--line-strong); border-bottom-width:2px; border-radius:4px; }
.shortcut.none { visibility:hidden; }
/* Settle / Restore: text, not a button box - the wait time's font and
   size, quieter at rest, cyan (the chrome colour) when pointed at. */
.settle { display:inline-flex; align-items:center; gap:3px; font-size:11px; line-height:18px; color:var(--muted); white-space:nowrap; cursor:pointer; }
.settle:hover, .settle:focus-visible { color:var(--cyan); }
.settle:focus-visible { outline:1px solid var(--cyan); outline-offset:1px; border-radius:2px; }
.pin { display:inline-flex; align-items:center; gap:3px; font-size:11px; line-height:18px; color:var(--muted); white-space:nowrap; cursor:pointer; }
.pin:hover, .pin:focus-visible { color:var(--cyan); }
.pin:focus-visible { outline:1px solid var(--cyan); outline-offset:1px; border-radius:2px; }
.pin.refused, .pin.refused:hover { color:var(--faint); cursor:default; }
/* A narrow column: the pin alone - lit when pinned, so Unpin still reads. */
.pin-icon-only .pin-word { display:none; }
.pin-icon-only .pin .action-icon { width:12px; height:12px; }
.pin-icon-only .pin.on { color:var(--cyan); }
.pin-icon-only .pin.on .action-icon { fill:currentColor; }
.snooze { display:inline-flex; align-items:center; height:18px; color:var(--muted); cursor:pointer; }
.snooze:hover, .snooze:focus-visible { color:var(--cyan); }
.snooze:focus-visible { outline:1px solid var(--cyan); outline-offset:1px; border-radius:2px; }
.snooze .action-icon { width:12px; height:12px; }
.snooze-pop { position:absolute; z-index:10; box-sizing:border-box; }
.action-icon { width:11px; height:11px; fill:none; stroke:currentColor; stroke-width:1.5; stroke-linecap:round; stroke-linejoin:round; }

/* Right-click: assign a Tab key. */
.project-head { cursor:pointer; }
.project-head:hover { color:var(--ink); }
.project-head:focus-visible { outline-offset:-2px; }
/* Name, then the fold chevron (quiet until the heading is pointed at or
   folded), then - folded - the amber count beside the name. */
.project-title { display:flex; align-items:center; gap:6px; min-width:0; }
.project-title .chev { flex:none; color:var(--faint); opacity:0; }
.project-head:hover .chev, .project-head:focus-visible .chev, .project-head.folded .chev { opacity:1; }
.folded-wait { font-weight:400; color:var(--waiting); }
.project-head.dragging { opacity:.5; }
.keymenu-scrim { position:fixed; inset:0; z-index:9; }
.keymenu { position:absolute; z-index:10; min-width:150px; padding:6px; display:flex; flex-direction:column; gap:2px; background:var(--panel-solid); border:1px solid var(--line-strong); border-radius:8px; box-shadow:0 8px 24px rgba(0,0,0,.35); }
.keymenu-title { margin:2px 6px 4px; font-size:10px; letter-spacing:.06em; text-transform:uppercase; color:var(--muted); }
.keymenu-item { display:flex; align-items:center; gap:8px; padding:4px 6px; border:0; border-radius:6px; background:none; color:var(--ink); font:11px var(--sans); text-align:left; }
.keymenu-item:hover:not(:disabled), .keymenu-item:focus-visible { background:var(--surface-hover); }
.keymenu-item:disabled { opacity:.45; }
.keymenu-item span { color:var(--muted); }
.keymenu-problem { margin:4px 6px 2px; max-width:220px; font-size:10px; line-height:1.35; color:var(--waiting); }
@keyframes eq { 50% { transform:scaleY(.5); } }
</style>
