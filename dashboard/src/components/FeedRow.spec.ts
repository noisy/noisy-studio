import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Utterance } from "../types";
import FeedRow from "./FeedRow.vue";

const base = { text: "x", detail: "", cost_usd: 0, agent: null, started_at: 0, updated_at: 0, committed_at: 0 };

describe("FeedRow", () => {
  it("draws live talk on both sides as live bubbles, and nothing else", () => {
    const live = (u: Utterance) => mount(FeedRow, { props: { utterance: u } }).get(".msg").classes("live");

    expect([
      live({ ...base, id: 1, role: "user", status: "delivered — to the live session", live: true }),
      live({ ...base, id: 2, role: "claude", status: "played — live session", live: true, speaker: "Grok" }),
      live({ ...base, id: 3, role: "claude", status: "played" }),
    ]).toEqual([true, true, false]);
  });
});
