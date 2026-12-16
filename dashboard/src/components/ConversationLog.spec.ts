import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Utterance } from "../types";
import { messagePartStates } from "../storybook/messagePartStates";
import { waits } from "../storybook/waitingForUser.fixture";
import ConversationLog from "./ConversationLog.vue";
import { fullDateTime } from "./messageTime";

function utterance(id: number, role: "user" | "claude"): Utterance {
  return {
    id,
    role,
    status: "played",
    text: `utterance ${id}`,
    detail: "",
    cost_usd: 0,
    agent: null,
    started_at: 0,
    updated_at: 0,
    committed_at: 0,
  };
}

describe("ConversationLog", () => {
  it("uses arbitrary agent metadata and preserves speaker labels", () => {
    const wrapper = mount(ConversationLog, {
      props: {
        utterances: [
          { ...utterance(1, "claude"), agent_label: "Build assistant" },
          { ...utterance(2, "claude"), agent_label: "Review partner", speaker: "researcher" },
          { ...utterance(3, "claude"), speaker: "viewer" },
          utterance(4, "claude"),
        ],
        speakerLabels: { viewer: "YouTube · Alice" },
      },
    });

    expect(wrapper.findAll(".who").map((element) => element.text())).toEqual([
      "BUILD ASSISTANT", "RESEARCHER · REVIEW PARTNER", "YOUTUBE · ALICE", "AGENT",
    ]);
  });
  it("keeps a message nobody received in view, where the user can clear it", () => {
    const wrapper = mount(ConversationLog, {
      props: { utterances: [{ ...utterance(1, "user"), status: "not delivered — waited over a day", delivery_detail: "It was not sent." }] },
    });

    expect(wrapper.text()).toContain("✕ NOT DELIVERED");
    expect(wrapper.text()).toContain("It was not sent.");
    expect(wrapper.find(".cancel").exists()).toBe(true);
  });
  it("renders oldest first so the newest message is at the bottom", () => {
    const wrapper = mount(ConversationLog, {
      props: { utterances: [utterance(3, "user"), utterance(1, "claude"), utterance(2, "user")] },
    });

    const texts = wrapper.findAll(".txt").map((n) => n.text());
    expect(texts).toEqual(["utterance 1", "utterance 2", "utterance 3"]);
  });

  it("picks the bubble flavor from the role", () => {
    const wrapper = mount(ConversationLog, {
      props: { utterances: [utterance(1, "claude"), utterance(2, "user")] },
    });

    const bubbles = wrapper.findAll(".msg");
    expect(bubbles[0].classes()).toContain("accent-violet");
    expect(bubbles[1].classes()).toContain("accent-amber");
  });

  it("never attributes the daemon's own speech to Claude", () => {
    const daemonCard = { ...utterance(1, "claude"), role: "daemon" as const };
    const wrapper = mount(ConversationLog, {
      props: { utterances: [daemonCard, utterance(2, "claude")] },
    });

    const whos = wrapper.findAll(".who").map((n) => n.text());
    expect(whos).toEqual(["NOISY STUDIO", "AGENT"]);
    expect(wrapper.findAll(".msg")[0].classes()).toContain("accent-cyan");
  });

  it("renders system rows as inline annotations, not bubbles", () => {
    const mic = {
      ...utterance(2, "user"), role: "system" as const,
      text: "MIC → Jabra Link 380", committed_at: 50,
    };
    const wrapper = mount(ConversationLog, {
      props: { utterances: [utterance(1, "user"), mic] },
    });

    expect(wrapper.find(".sysrow").text()).toContain("MIC → Jabra Link 380");
    expect(wrapper.findAll(".msg")).toHaveLength(1);
  });

  it("draws the processed line: busy row between history and waiting messages", () => {
    const activity = { text: "Edit · App.vue", at: 0 };
    const delivered = { ...utterance(1, "user"), status: "delivered to Claude", committed_at: 10 };
    const awaitingA = { ...utterance(2, "user"), status: "ready — awaiting pickup", committed_at: 20 };
    const awaitingB = { ...utterance(3, "user"), status: "ready — awaiting pickup", committed_at: 30 };
    const wrapper = mount(ConversationLog, {
      props: { utterances: [delivered, awaitingA, awaitingB], activity },
    });

    const feedChildren = wrapper.find(".feed").element.children;
    // history, THE LINE, then both awaiting messages below it
    expect(feedChildren[1].className).toContain("busyrow");
    expect(feedChildren.length).toBe(4);

    // with nothing waiting it still shows — at the timeline's end
    const noAwaiting = mount(ConversationLog, {
      props: { utterances: [delivered], activity },
    });
    const children = noAwaiting.find(".feed").element.children;
    expect(children[children.length - 1].className).toContain("busyrow");
  });

  it("never renders in-flight speech below waiting messages", () => {
    // The reply started PLAYING after the transcripts queued (later
    // committed_at) — but present outranks future: it must sit ABOVE them.
    const awaiting = { ...utterance(1, "user"), status: "ready — awaiting pickup", committed_at: 10 };
    const playing = { ...utterance(2, "claude"), status: "playing through speakers…", committed_at: 20 };
    const wrapper = mount(ConversationLog, {
      props: { utterances: [awaiting, playing], playingId: 2 },
    });

    const texts = wrapper.findAll(".txt").map((n) => n.text());
    expect(texts).toEqual(["utterance 2", "utterance 1"]);
  });

  it("keeps a replayed card in its chronological slot while it re-synthesizes", async () => {
    // Voice change + replay: the card re-enters the pipeline, but it is
    // history being re-heard — it must not sink below newer played cards
    // and jump back when done.
    const three = { ...utterance(3, "claude"), committed_at: 30 };
    const four = { ...utterance(4, "claude"), committed_at: 40 };
    const wrapper = mount(ConversationLog, { props: { utterances: [three, four] } });

    await wrapper.setProps({
      utterances: [{ ...three, status: "synthesizing (Grok TTS)…" }, four],
    });

    const texts = wrapper.findAll(".txt").map((n) => n.text());
    expect(texts).toEqual(["utterance 3", "utterance 4"]);
  });

  it("shows an empty-state line without utterances", () => {
    const wrapper = mount(ConversationLog, { props: { utterances: [] } });

    expect(wrapper.find(".empty").exists()).toBe(true);
  });

  it("orders by commit time — a reply that arrived mid-composition sits above", () => {
    // User started composing at t=10 (lower id would win an id-sort),
    // Claude's reply arrived at t=20, the user finished at t=30.
    const users = { ...utterance(1, "user"), started_at: 10, committed_at: 30 };
    const claudes = { ...utterance(2, "claude"), started_at: 20, committed_at: 20 };

    const wrapper = mount(ConversationLog, { props: { utterances: [users, claudes] } });

    const texts = wrapper.findAll(".txt").map((n) => n.text());
    expect(texts).toEqual(["utterance 2", "utterance 1"]);
  });

  it("keeps the composition in the slot even when a reply arrives after it", () => {
    // User started composing at t=10; Claude's reply landed at t=20 and
    // sorts after it — the reply must join the feed, not push the
    // composition out of the slot.
    const composing = { ...utterance(1, "user"), status: "recording…", started_at: 10, committed_at: 0 };
    const reply = { ...utterance(2, "claude"), started_at: 20, committed_at: 20 };

    const wrapper = mount(ConversationLog, { props: { utterances: [composing, reply] } });

    expect(wrapper.find(".liveslot .msg").exists()).toBe(true);
    expect(wrapper.findAll(".feed .msg")).toHaveLength(1);
    expect(wrapper.find(".feed .txt").text()).toBe("utterance 2");
  });

  it("renders the in-progress utterance in the reserved live slot", () => {
    const recording = { ...utterance(3, "user"), status: "recording…" };
    const wrapper = mount(ConversationLog, {
      props: { utterances: [utterance(1, "user"), utterance(2, "claude"), recording] },
    });

    expect(wrapper.find(".liveslot .msg").exists()).toBe(true);
    expect(wrapper.findAll(".feed .msg")).toHaveLength(2);
  });

  it("keeps the live slot reserved (present) when nothing is in progress", () => {
    const wrapper = mount(ConversationLog, {
      props: { utterances: [utterance(1, "user")] },
    });

    expect(wrapper.find(".liveslot").exists()).toBe(true);
    expect(wrapper.find(".liveslot .msg").exists()).toBe(false);
  });

  it("hides never-became-speech noise and cancellations, keeps STT errors", () => {
    const noise = { ...utterance(1, "user"), status: "empty — no speech" };
    const tooShort = { ...utterance(2, "user"), status: "dropped — too short" };
    const sttError = { ...utterance(3, "user"), status: "transcription error" };
    const cancelled = { ...utterance(5, "user"), status: "cancelled by you" };

    const wrapper = mount(ConversationLog, {
      props: { utterances: [noise, tooShort, sttError, cancelled, utterance(4, "claude")] },
    });

    expect(wrapper.findAll(".msg")).toHaveLength(2);
    expect(wrapper.text()).toContain("utterance 3");
  });

  it("marks the bubble whose playback is on the speakers", () => {
    const wrapper = mount(ConversationLog, {
      props: { utterances: [utterance(1, "claude"), utterance(2, "claude")], playingId: 2 },
    });

    // Idle bubble: one replay affordance. Playing bubble: transport
    // controls - pause (⏸) plus skip (⏭), replay hidden while it plays.
    const buttons = wrapper.findAll(".replay");
    expect(buttons).toHaveLength(3);
    expect(buttons[0].text()).toContain("▶");
    expect(buttons[1].text()).toBe("⏸");
    expect(buttons[2].text()).toBe("⏭");
  });

  it("flips pause to resume when playback is paused", () => {
    const wrapper = mount(ConversationLog, {
      props: {
        utterances: [utterance(1, "claude")],
        playingId: 1,
        playbackPaused: true,
      },
    });

    const buttons = wrapper.findAll(".replay");
    expect(buttons[0].text()).toBe("▶");
    expect(buttons[1].text()).toBe("⏭");
  });
});

it("explains trimmed history instead of showing the new-conversation empty state", () => {
  const wrapper = mount(ConversationLog, { props: { utterances: [], historyTrimmed: true } });

  expect(wrapper.get('[role="note"]').text()).toBe("Older messages are no longer kept. Showing recent history.");
  expect(wrapper.text()).not.toContain("Start a conversation");
});

it("says when each message was said relative to now, with the full date on hover", () => {
  const said = Math.floor(Date.now() / 1000) - 5 * 60 - 30; // mid-minute: the shared clock may have read the time a moment earlier
  const wrapper = mount(ConversationLog, { props: { utterances: [{ ...utterance(1, "user"), started_at: said }, { ...utterance(2, "claude"), started_at: said }] } });

  expect(wrapper.findAll(".tm").map((t) => [t.text(), t.attributes("title")])).toEqual([["5 min ago", fullDateTime(said)], ["5 min ago", fullDateTime(said)]]);
});

describe("a long message in parts (#38)", () => {
  const tags = (wrapper: ReturnType<typeof mount>) => wrapper.findAll(".parttag").map((n) => n.text());

  it("shows the part being transcribed in the feed while the next part records", () => {
    const wrapper = mount(ConversationLog, { props: { utterances: messagePartStates.PartInProgress } });

    expect([tags(wrapper), wrapper.find(".liveslot .parttag").text()]).toEqual([["Part 1 · continues…", "Part 2"], "Part 2"]);
    expect(wrapper.find(".feed .msg.accent-amber .st").text()).toBe("◌ TRANSCRIBING");
  });

  it("keeps part 1 on its own, still continuing, while the final part is transcribed", () => {
    const wrapper = mount(ConversationLog, { props: { utterances: messagePartStates.FinalPartTranscribing } });

    expect([tags(wrapper), wrapper.findAll(".partname")]).toEqual([["Part 1 · continues…", "Part 2"], []]);
  });

  it("stacks a finished message's parts under one header", () => {
    const wrapper = mount(ConversationLog, { props: { utterances: messagePartStates.Stacked } });
    const you = wrapper.findAll(".msg.accent-amber");

    expect(you).toHaveLength(1);
    expect(you[0].findAll(".partname").map((n) => n.text())).toEqual(["Part 1 · ✓ DELIVERED", "Part 2"]);
    expect([tags(wrapper), you[0].find(".mfoot").text()]).toEqual([[], "182.4s audio · 2 parts$0.0042"]);
  });

  it("drops the continues tag once the last part was scratched", () => {
    const wrapper = mount(ConversationLog, { props: { utterances: messagePartStates.LastPartScratched } });

    expect([tags(wrapper), wrapper.findAll(".partname").map((n) => n.text()), wrapper.find(".msg.accent-amber .mfoot span").text()]).toEqual(
      [[], ["Part 1"], "170.0s audio · 1 part"]);
  });

  it("recalls every part of a stack that still waits for pickup", async () => {
    const waiting = messagePartStates.Stacked.map((u) => (u.role === "user" ? { ...u, status: "ready — awaiting pickup" } : u));
    const wrapper = mount(ConversationLog, { props: { utterances: waiting } });

    await wrapper.find(".cancel").trigger("click");

    expect(wrapper.emitted("cancel")?.map(([u]) => (u as Utterance).id)).toEqual([2, 3]);
  });
});

it("shows what the agent is stuck on between the history and your waiting messages", () => {
  const wrapper = mount(ConversationLog, { props: {
    utterances: [utterance(1, "claude"), { ...utterance(2, "user"), status: "ready — awaiting pickup" }],
    asks: waits().question,
  } });

  const rows = [...wrapper.get(".feed").element.children].map((row) => (row.classList.contains("waitcard") ? "asks" : "message"));
  expect(rows).toEqual(["message", "asks", "message"]);
  expect(wrapper.get(".waitcard").text()).toContain("Where should the retry queue live?");
});

it("shows what a new conversation asks instead of the empty-state line", () => {
  const wrapper = mount(ConversationLog, { props: { utterances: [], asks: waits().plan } });

  expect([wrapper.find(".waitcard").exists(), wrapper.find(".empty").exists()]).toEqual([true, false]);
});
