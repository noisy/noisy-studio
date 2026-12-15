import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import { createIntents, intentKey } from "../composables/useIntents";
import type { DaemonStatus, Utterance } from "../types";
import TextComposer from "./TextComposer.vue";
import { sendConversationMessage } from "../api/client";
import { useTextComposer } from "../composables/useTextComposer";

vi.mock("../api/client", () => ({ sendConversationMessage: vi.fn(async () => ({ utterance_id: 7 })) }));
const sent = vi.mocked(sendConversationMessage);

describe("TextComposer", () => {
  beforeEach(() => {
    sent.mockClear();
    const composer = useTextComposer();
    for (const agent of ["codex", "claude-1"]) { composer.setOpen(agent, false); composer.drafts[agent] = ""; }
  });

  it("starts as an icon and opens per conversation", async () => {
    const here = mount(TextComposer, { props: { agent: "codex" } });
    const closedAtFirst = here.find("textarea").exists();
    await here.get('button[aria-label="Type a message"]').trigger("click");
    const elsewhere = mount(TextComposer, { props: { agent: "claude-1" } });

    expect([closedAtFirst, here.find("textarea").exists(), elsewhere.find("textarea").exists()]).toEqual([false, true, false]);
  });

  it("sends with Enter, keeps Shift+Enter for a new line, and clears after sending", async () => {
    useTextComposer().setOpen("codex", true);
    const w = mount(TextComposer, { props: { agent: "codex" } });
    await w.get("textarea").setValue("  quietly: is the build green?  ");
    await w.get("textarea").trigger("keydown", { key: "Enter", shiftKey: true });
    const afterShiftEnter = sent.mock.calls.length;
    await w.get("textarea").trigger("keydown", { key: "Enter" });
    await flushPromises();

    expect([afterShiftEnter, sent.mock.calls, (w.get("textarea").element as HTMLTextAreaElement).value])
      .toEqual([0, [["codex", "quietly: is the build green?"]], ""]);
  });

  it("keeps the text and says so when sending fails", async () => {
    sent.mockRejectedValueOnce(new Error("HTTP 500"));
    useTextComposer().setOpen("codex", true);
    const w = mount(TextComposer, { props: { agent: "codex" } });
    await w.get("textarea").setValue("still here?");
    await w.get("form").trigger("submit");
    await flushPromises();

    expect([(w.get("textarea").element as HTMLTextAreaElement).value, w.get('[role="alert"]').text()])
      .toEqual(["still here?", "Not sent - the voice service did not answer. Your text is kept; send it again."]);
  });

  it("keeps each conversation's unsent text apart", async () => {
    const composer = useTextComposer();
    composer.setOpen("codex", true);
    composer.setOpen("claude-1", true);
    const w = mount(TextComposer, { props: { agent: "codex" } });
    await w.get("textarea").setValue("draft for codex");
    await w.setProps({ agent: "claude-1" });
    const other = (w.get("textarea").element as HTMLTextAreaElement).value;
    await w.setProps({ agent: "codex" });

    expect([other, (w.get("textarea").element as HTMLTextAreaElement).value]).toEqual(["", "draft for codex"]);
  });

  it("sends nothing blank or while the service is offline", async () => {
    useTextComposer().setOpen("codex", true);
    const w = mount(TextComposer, { props: { agent: "codex", disabled: true } });
    await w.get("form").trigger("submit");
    await w.setProps({ disabled: false });
    await w.get("textarea").setValue("   ");
    await w.get("textarea").trigger("keydown", { key: "Enter" });

    expect(sent).not.toHaveBeenCalled();
  });
});

it("keeps a new draft typed while a previous message is pending", async () => {
  let finish!: () => void;
  sent.mockImplementationOnce(() => new Promise(resolve => { finish = () => resolve({utterance_id: 1}); }));
  useTextComposer().setOpen("codex", true);
  const w = mount(TextComposer, { props: { agent: "codex" } });
  await w.get("textarea").setValue("First");
  await w.get("form").trigger("submit");
  await w.get("textarea").setValue("Next");
  finish();
  await flushPromises();
  expect(w.get("textarea").element.value).toBe("Next");
  w.unmount();
});

it("treats a receipt as sent and says unconfirmed, not failed, until a snapshot shows the message", async () => {
  vi.useFakeTimers();
  const report = vi.fn();
  const intents = createIntents(ref({} as DaemonStatus), ref(false), report, vi.fn());
  useTextComposer().setOpen("codex", true);
  const w = mount(TextComposer, { props: { agent: "codex" }, global: { provide: { [intentKey as symbol]: intents } } });
  await w.get("textarea").setValue("First");
  await w.get("form").trigger("submit");
  // A stalled stream: no snapshot for longer than any confirmation limit.
  await vi.advanceTimersByTimeAsync(10000);
  const stalled = [w.get("textarea").element.value, w.find('[role="alert"]').exists(), w.get('[role="status"]').text(), report.mock.calls];
  intents.applied([{ agent: "codex", id: 6 } as Utterance]);
  await flushPromises();
  const unrelated = w.find('[role="status"]').exists();
  intents.applied([{ agent: "codex", id: 7 } as Utterance]);
  await flushPromises();

  expect([...stalled, unrelated, w.find('[role="status"]').exists()])
    .toEqual(["", false, expect.stringContaining("not in the conversation yet"), [], true, false]);
  w.unmount();
  vi.useRealTimers();
});

it("is confirmed by a patch that reuses the same utterance list", async () => {
  const intents = createIntents(ref({} as DaemonStatus), ref(false), vi.fn(), vi.fn());
  const all: Utterance[] = [];
  useTextComposer().setOpen("codex", true);
  const w = mount(TextComposer, { props: { agent: "codex" }, global: { provide: { [intentKey as symbol]: intents } } });
  intents.applied(all);
  await w.get("textarea").setValue("First");
  await w.get("form").trigger("submit");
  await flushPromises();
  const before = w.find('[role="status"]').exists();
  all.push({ agent: "codex", id: 7 } as Utterance);
  intents.applied(all);
  await flushPromises();

  expect([before, w.find('[role="status"]').exists()]).toEqual([true, false]);
  w.unmount();
});

it("is confirmed at once when the snapshot shows the message before its receipt", async () => {
  const intents = createIntents(ref({} as DaemonStatus), ref(false), vi.fn(), vi.fn());
  sent.mockImplementationOnce(async () => {
    intents.applied([{ agent: "codex", id: 7 } as Utterance]);
    return { utterance_id: 7 };
  });
  useTextComposer().setOpen("codex", true);
  const w = mount(TextComposer, { props: { agent: "codex" }, global: { provide: { [intentKey as symbol]: intents } } });
  await w.get("textarea").setValue("First");
  await w.get("form").trigger("submit");
  await flushPromises();

  expect([w.get("textarea").element.value, w.find('[role="status"]').exists()]).toEqual(["", false]);
  w.unmount();
});
