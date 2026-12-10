import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import UserBubble from "./UserBubble.vue";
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
    [CONTEXT, { kind: "context", title: "Asks for context: parkowanie sesji" }],
    [TALK, { kind: "talk", title: "The live talk since the last update" }],
    ["Zwykła wiadomość od Krzysztofa", null],
  ])("reads %#", (text, relay) => {
    expect(parseRealtimeRelay(text)).toEqual(relay);
  });
});

const utterance = (text: string): Utterance => ({
  id: 1, role: "user", status: "delivered to Claude", text, detail: "", cost_usd: 0, agent: null,
  started_at: Date.now() / 1000, updated_at: Date.now() / 1000, committed_at: Date.now() / 1000,
});

describe("a message the real-time model forwarded", () => {
  it("is folded to what it asks and unfolds to the full text on click", async () => {
    const wrapper = mount(UserBubble, { props: { utterance: utterance(QUESTION) } });
    const folded = { title: wrapper.get(".fold-title").text(), full: wrapper.find(".txt").exists(), who: wrapper.get(".who").text() };
    await wrapper.get(".fold").trigger("click");

    expect([folded, wrapper.get(".fold").attributes("aria-expanded"), wrapper.get(".txt").text()]).toEqual([
      { title: "Jak idą testy modułu real-time?", full: false, who: "YOU · VIA REAL-TIME" }, "true", QUESTION]);
  });

  it("leaves your own messages as they are", () => {
    const wrapper = mount(UserBubble, { props: { utterance: utterance("Dobra, to teraz prawy panel.") } });

    expect([wrapper.find(".fold").exists(), wrapper.get(".txt").text()]).toEqual([false, "Dobra, to teraz prawy panel."]);
  });
});
