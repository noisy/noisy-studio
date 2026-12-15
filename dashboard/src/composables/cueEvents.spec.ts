import { describe, expect, it } from "vitest";
import type { Utterance } from "../types";
import { detectCues, snapshotUtterances } from "./cueEvents";

function utterance(id: number, role: "user" | "claude", status: string): Utterance {
  return {
    id, role, status, text: "x", detail: "", cost_usd: 0, agent: null,
    started_at: 0, updated_at: 0, committed_at: 0,
  };
}

describe("detectCues", () => {
  it("cues commitment and delivery as the user's message advances", () => {
    const recording = [utterance(1, "user", "transcribing (live)…")];
    const ready = [utterance(1, "user", "ready — awaiting pickup")];
    const delivered = [utterance(1, "user", "delivered to Claude")];

    expect(detectCues(snapshotUtterances(recording), ready, false)).toEqual(["committed"]);
    expect(detectCues(snapshotUtterances(ready), delivered, false)).toEqual(["delivered"]);
  });

  it("cues a new claude card — as unheard when the voice is muted", () => {
    const before = snapshotUtterances([utterance(1, "user", "delivered to Claude")]);
    const withReply = [
      utterance(1, "user", "delivered to Claude"),
      utterance(2, "claude", "queued"),
    ];

    expect(detectCues(before, withReply, false)).toEqual(["claude"]);
    expect(detectCues(before, withReply, true)).toEqual(["unheard"]);
  });

  it("stays silent for live talk - it is heard as it happens", () => {
    const before = snapshotUtterances([utterance(1, "user", "delivered to Claude")]);
    const withLiveTalk = [
      utterance(1, "user", "delivered to Claude"),
      { ...utterance(2, "user", "delivered — to the live session"), live: true },
      { ...utterance(3, "claude", "played — live session"), live: true, speaker: "Grok" },
    ];

    expect(detectCues(before, withLiveTalk, false)).toEqual([]);
  });

  it("stays silent for history backfill and unchanged snapshots", () => {
    const history = [utterance(1, "claude", "played"), utterance(2, "user", "delivered to Claude")];

    expect(detectCues(snapshotUtterances([]), history, false)).toEqual([]);
    expect(detectCues(snapshotUtterances(history), history, false)).toEqual([]);
  });

  it("stays silent when the whole list swaps — that's an agent tab switch", () => {
    // Every card of the other agent's history is "new" to the snapshot;
    // cueing them all would stack N blips into one very loud blast.
    const mine = snapshotUtterances([utterance(1, "claude", "played")]);
    const theirs = [
      utterance(10, "claude", "played"),
      utterance(11, "claude", "played"),
      utterance(12, "user", "delivered to Claude"),
    ];

    expect(detectCues(mine, theirs, false)).toEqual([]);
  });

  it("plays each cue kind once per tick, even for a burst of new cards", () => {
    const before = snapshotUtterances([utterance(1, "user", "delivered to Claude")]);
    const burst = [
      utterance(1, "user", "delivered to Claude"),
      utterance(2, "claude", "queued"),
      utterance(3, "claude", "queued"),
      utterance(4, "claude", "queued"),
    ];

    expect(detectCues(before, burst, false)).toEqual(["claude"]);
  });
});

it("cues actual pickup after an offline interval, even for an agent named Ready Player", () => {
  const transcribing = [utterance(1, "user", "transcribing (live)…")];
  const offline = [utterance(1, "user", "undelivered — no listener on this tab (session offline)")];
  const delivered = [utterance(1, "user", "delivered to Ready Player")];

  expect(detectCues(snapshotUtterances(transcribing), offline, false)).toEqual([]);
  expect(detectCues(snapshotUtterances(offline), delivered, false)).toEqual(["delivered"]);
  expect(detectCues(snapshotUtterances(transcribing), delivered, false)).toEqual(["delivered"]);
});

it("cues an actual delivery when only the code changed", () => {
  const card = { ...utterance(1, "user", "same wording"), status_coded_text: "same wording", status_code: "undelivered" };
  const delivered = { ...card, status_code: "delivered" };
  expect(detectCues(snapshotUtterances([card]), [delivered], false)).toEqual(["delivered"]);
  expect(detectCues(snapshotUtterances([delivered]), [{ ...delivered, status: "changed", status_coded_text: "changed" }], false)).toEqual([]);
});

it("does not announce a final live caption as a queue pickup", () => {
  const partial = { ...utterance(1, "user", "caption"), live: true, status_coded_text: "caption", status_code: "transcribing" };
  const final = { ...partial, status_code: "delivered" };
  expect(detectCues(snapshotUtterances([partial]), [final], false)).toEqual([]);
});

describe("a long message in parts (#38)", () => {
  const part = (id: number, status: string, fields: Partial<Utterance>) => ({ ...utterance(id, "user", status), ...fields });

  it("plays the part cue when the next part opens, not the end-of-message tick", () => {
    const recording = [part(1, "recording…", {})];
    const checkpoint = [
      part(1, "transcribing (live)…", { message_id: 1, part: 1, final: false }),
      part(2, "recording…", { message_id: 1, part: 2 }),
    ];
    const firstReady = [
      part(1, "ready — awaiting pickup", { message_id: 1, part: 1, final: false }),
      part(2, "recording…", { message_id: 1, part: 2 }),
    ];

    expect(detectCues(snapshotUtterances(recording), checkpoint, false)).toEqual(["part"]);
    expect(detectCues(snapshotUtterances(checkpoint), firstReady, false)).toEqual([]);
  });

  it("ticks committed once the final part is transcribed", () => {
    const transcribing = [part(2, "transcribing (live)…", { message_id: 1, part: 2, final: true })];
    const ready = [part(2, "ready — awaiting pickup", { message_id: 1, part: 2, final: true })];

    expect(detectCues(snapshotUtterances(transcribing), ready, false)).toEqual(["committed"]);
  });
});
