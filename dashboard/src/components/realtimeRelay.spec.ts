import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import AgentBubble from "./AgentBubble.vue";
import FeedRow from "./FeedRow.vue";
import { parseRealtimeRelay } from "./realtimeRelay";
import type { Utterance } from "../types";

const QUESTION = "[REAL-TIME MODEL] Krzysztof rozmawia teraz głosowo z real-time modelem, który zna tę rozmowę. "
  + "Real-time model przekazuje w jego imieniu: «Jak idą testy modułu real-time?». Sprawdź w kodzie lub na dysku.";
const CONTEXT = "[REAL-TIME MODEL] Real-time model, z którym Krzysztof rozmawia głosowo, prosi o kontekst: «parkowanie sesji». "
  + "Nie odpowiadaj przez speak.";
const TALK = "[REAL-TIME MODEL] Zapis rozmowy na żywo od ostatniej aktualizacji - nie odpowiadaj na każde zdanie:\nKrzysztof: hej";

describe("parseRealtimeRelay", () => {
  it.each([
    [QUESTION, { kind: "question", title: "Jak idą testy modułu real-time?" }],
    [CONTEXT, { kind: "context", title: "parkowanie sesji" }],
    [TALK, { kind: "talk", title: "" }],
    ["Zwykła wiadomość od Krzysztofa", null],
  ])("reads %#", (text, relay) => {
    expect(parseRealtimeRelay(text)).toEqual(relay);
  });
});

const utterance = (text: string): Utterance => ({
  id: 1, role: "user", status: "delivered to Claude", text, detail: "", cost_usd: 0, agent: null,
  started_at: Date.now() / 1000, updated_at: Date.now() / 1000, committed_at: Date.now() / 1000,
});

describe("what the real-time model sent the reasoning model", () => {
  it("is an event row on its side, one line of what it asked, the full text on click", async () => {
    const wrapper = mount(FeedRow, { props: { utterance: utterance(QUESTION) } });
    const folded = { bubble: wrapper.find(".msg").exists(), line: wrapper.get(".rt-text").text(), full: wrapper.find(".rt-full").exists() };
    await wrapper.get(".rt-line").trigger("click");

    expect([folded, wrapper.get(".rt-full").text()]).toEqual([
      { bubble: false, line: "Asked: Jak idą testy modułu real-time?", full: false }, QUESTION]);
  });

  it.each([
    [CONTEXT, "Asked for context: parkowanie sesji"],
    [TALK, "Sent the live talk to the reasoning model"],
  ])("says in one line what it sent: %#", (text, line) => {
    expect(mount(FeedRow, { props: { utterance: utterance(text) } }).get(".rt-text").text()).toBe(line);
  });

  it("leaves your own messages as bubbles", () => {
    const wrapper = mount(FeedRow, { props: { utterance: utterance("Dobra, to teraz prawy panel.") } });

    expect([wrapper.find(".rt-action").exists(), wrapper.get(".txt").text()]).toEqual([false, "Dobra, to teraz prawy panel."]);
  });
});

describe("a reasoning-model answer a real-time session voices", () => {
  const answer = (status: string): Utterance => ({
    id: 2, role: "claude", status, text: "Audyt zleciłem osobnemu agentowi. Raport powie, co lokalizować.", detail: "", cost_usd: 0,
    agent: null, agent_label: "Agent", started_at: Date.now() / 1000, updated_at: Date.now() / 1000, committed_at: Date.now() / 1000,
  });

  it.each(["queued — waiting for real-time", "played — voiced by real-time"])("folds to its first sentence while %s", async status => {
    const wrapper = mount(AgentBubble, { props: { utterance: answer(status) } });
    const folded = [wrapper.get(".who").text(), wrapper.get(".fold-title").text(), wrapper.find(".txt").exists()];
    await wrapper.get(".fold").trigger("click");

    expect([folded, wrapper.get(".txt").text()]).toEqual([
      ["AGENT · VIA REAL-TIME", "Audyt zleciłem osobnemu agentowi.", false], "Audyt zleciłem osobnemu agentowi. Raport powie, co lokalizować."]);
  });

  it("stays whole when it was played as an ordinary reply", () => {
    const wrapper = mount(AgentBubble, { props: { utterance: answer("played") } });

    expect([wrapper.find(".fold").exists(), wrapper.get(".who").text()]).toEqual([false, "AGENT"]);
  });
});
