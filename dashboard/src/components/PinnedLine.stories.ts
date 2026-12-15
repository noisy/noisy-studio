import type { Meta, StoryObj } from "@storybook/vue3";
import PinnedLine from "./PinnedLine.vue";
import type { DaemonStatus } from "../types";

const meta: Meta<typeof PinnedLine> = { title: "Dashboard/PinnedLine", component: PinnedLine };
export default meta;

const status = (patch: Partial<DaemonStatus> = {}) => ({
  agents: { release: 1, limits: 2, ci: 3 }, listening_mode: "pinned", active_agent: "ci", pinned_agents: ["release", "limits"], muted_agents: [], ...patch,
}) as unknown as DaemonStatus;
const STATES: { caption: string; agent: string; status: DaemonStatus }[] = [
  { caption: "Opened, not pinned · the mic followed, so it is heard - Pin keeps it", agent: "ci", status: status() },
  { caption: "Pinned", agent: "release", status: status({ active_agent: "release" }) },
  { caption: "Viewed without the mic, not pinned · its messages wait", agent: "ci", status: status({ active_agent: "release" }) },
  { caption: "Muted by hand · cannot be pinned", agent: "ci", status: status({ muted_agents: ["ci"] }) },
  { caption: "Pinned, then muted by hand · Unpin stays", agent: "limits", status: status({ muted_agents: ["limits"] }) },
  { caption: "Pinned, all agents muted · it does not say you hear it", agent: "release", status: status({ active_agent: "release", voice_muted: true }) },
  { caption: "Pinned, a real-time session talks elsewhere · its messages wait", agent: "release", status: status({ realtime_agent: "ci" }) },
  { caption: "Focus or ADHD · no line at all", agent: "ci", status: status({ listening_mode: "focus" }) },
];

/** The line on top of the open conversation in Pinned mode. One height in
 *  every state, so switching conversations never moves the log. */
export const StateMatrix: StoryObj = {
  render: () => ({
    components: { PinnedLine },
    setup: () => ({ STATES }),
    template: `<div style="display:grid;gap:14px;padding:20px;width:560px;background:var(--bg0);color:var(--ink);font:13px var(--sans)">
      <div v-for="s in STATES" :key="s.caption">
        <div style="font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:4px">{{ s.caption }}</div>
        <PinnedLine :status="s.status" :agent="s.agent" />
      </div>
    </div>`,
  }),
};

/** You opened a conversation that is not pinned: the clear Pin action. */
export const OpenedUnpinned: StoryObj<typeof PinnedLine> = {
  args: { status: status(), agent: "ci" },
  decorators: [() => ({ template: '<div style="width:560px;padding:20px;background:var(--bg0)"><story /></div>' })],
};
