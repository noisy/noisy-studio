import { intentStory } from "../storybook/intent.fixture";
import type { Meta, StoryObj } from "@storybook/vue3";
import "../styles/dashboard.css";
import TextComposer from "./TextComposer.vue";
import { useTextComposer } from "../composables/useTextComposer";

const meta: Meta<typeof TextComposer> = { component: TextComposer, title: "Dashboard/TextComposer" };
export default meta;
type Story = StoryObj<typeof TextComposer>;

/** Under the conversation, as in the app: audio first, so a closed box is a small icon. */
function under(agent: string, open: boolean, draft = ""): Story {
  return {
    render: () => {
      const composer = useTextComposer();
      composer.setOpen(agent, open);
      composer.drafts[agent] = draft;
      return {
        components: { TextComposer },
        setup: () => ({ agent }),
        template: `<main class="hud" style="height:auto;padding:20px"><div class="convo-main" style="max-width:720px">
          <p style="margin:0 0 4px;color:var(--muted);font-size:12px">… the conversation's last bubble</p>
          <TextComposer :agent="agent" /></div></main>`,
      };
    },
  };
}

export const Closed = under("story-closed", false);
/** Open in this conversation, with an unsent draft of several lines; Enter sends it. */
export const OpenWithDraft = under("story-open", true, "Quietly, I'm in a meeting:\nis the release build green?");
export const OpenEmpty = under("story-empty", true);
/** The service is offline: the box stays, sending waits for it. */
export const Offline: Story = {
  render: () => {
    useTextComposer().setOpen("story-offline", true);
    return { components: { TextComposer }, template: `<main class="hud" style="height:auto;padding:20px"><TextComposer agent="story-offline" disabled /></main>` };
  },
};

const clickSend = ({ canvasElement }: { canvasElement: HTMLElement }) => {
  canvasElement.querySelector<HTMLButtonElement>(".send")?.click();
};
export const Pending = { ...OpenWithDraft, decorators: [intentStory("pending")] };
/** Sent while offline: the form says so and keeps the text. The corner
 * notice stays quiet - an inline failure is not repeated there. */
export const Refused = { ...OpenWithDraft, decorators: [intentStory("refused")], play: clickSend };
// The draft remains in the field until the voice service answers.
export const SendingWithDraft = { ...Pending, play: clickSend };
/** Accepted (the daemon returned its id) but no snapshot shows it yet: the
 * draft is cleared so a resend cannot duplicate it, and the note is amber. */
export const Unconfirmed = { ...OpenWithDraft, decorators: [intentStory("unconfirmed")], play: clickSend };
