import { intentStory } from "../../storybook/intent.fixture";
import type { Meta, StoryObj } from "@storybook/vue3";
import { resetScenario, setTaskProgressFixture } from "../../storybook/daemon.fixture";
import type { DaemonStatus } from "../../types";
import TaskReview from "./TaskReview.vue";
import type { ReviewTarget } from "./types";

/** The task review page: the agent's result framed under the feedback
 *  controls (approve, reject, talk to the thread). Opened from "Review ↗" in
 *  the task panel; wears the app's theme like everything else. */
const meta: Meta<typeof TaskReview> = { title: "Dashboard/TaskReview", component: TaskReview, parameters: { layout: "fullscreen" } };
export default meta;

const target = (): ReviewTarget => ({
  agent: "codex",
  task: {
    report: {
      task_id: "task-1", revision: 1, title: "Task review layout", state: "done", completed: 3, total: 3,
      participant: "child-1", role: "Dashboard agent", model: "GPT-6 Sol",
      review: { label: "Review Stage preview", url: new URL("/iframe.html?id=lab-stage-crew--just-faces&viewMode=story", window.location.href).href },
    },
    updated_at: Date.now() / 1000, review_state: "unopened", stale: false,
  },
});

/** Opened, nothing decided yet. */
export const Open: StoryObj<typeof TaskReview> = {
  render: () => {
    resetScenario("conversation", { agent_labels: { codex: "Bug fixing", claude: "Code review", docs: "Documentation" } });
    const review = target();
    setTaskProgressFixture({ threads: { codex: { [review.task.report.task_id]: review.task } }, error: null });
    const status = { active_agent: "codex", agent_labels: { codex: "Bug fixing" }, agent_voices: { codex: "lux" }, muted: false, detection_mode: "ptt", ptt_held: false, recording: false } as unknown as DaemonStatus;
    return { components: { TaskReview }, setup: () => ({ target: review, status }), template: `<TaskReview :target="target" :status="status" :offline="false" :utterances="[]" />` };
  },
};

export const Pending = { ...Open, decorators: [intentStory("pending")] };
export const Refused = { ...Open, decorators: [intentStory("refused")] };
