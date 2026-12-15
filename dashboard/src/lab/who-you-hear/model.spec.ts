import { describe, expect, it } from "vitest";
import { initialWorld } from "./fixtures";
import { hears, moveMic, newMessage, nextClip, pick, seatOn, setMode, unpick } from "./model";

const heard = (world: ReturnType<typeof initialWorld>) =>
  ["release", "uploads", "limits", "docs", "ci", "copy", "export"].filter((id) => hears(world, id));

describe("who you hear", () => {
  it("hears only the mic's conversation in Focus with nothing picked", () => {
    expect(heard(initialWorld())).toEqual(["release"]);
  });

  it("hears everyone but the hand-muted in ADHD", () => {
    expect(heard(setMode(initialWorld(), "adhd"))).toEqual(["release", "uploads", "limits", "docs", "ci", "export"]);
  });

  it("queues a picked conversation's parked messages behind the clip that plays", () => {
    const world = pick(initialWorld(), "ci").world;
    expect([world.playing?.from, world.queue.map((clip) => clip.from), world.waiting.ci]).toEqual(["release", ["ci", "ci"], undefined]);
  });

  it("drops the row the mic left unless it was picked", () => {
    const world = moveMic(initialWorld(["limits"]), "docs");
    expect(heard(world)).toEqual(["limits", "docs"]);
  });

  it("keeps a picked row heard after the mic leaves it", () => {
    const world = moveMic(moveMic(initialWorld(["limits"]), "limits"), "docs");
    expect(heard(world)).toEqual(["limits", "docs"]);
  });

  it("cuts a clip whose conversation leaves the set and parks it", () => {
    const world = unpick(nextClip(initialWorld(["limits"])), "limits");
    expect([world.playing, world.waiting.limits]).toEqual([null, 1]);
  });

  it("parks a message from a conversation you do not hear", () => {
    expect(newMessage(initialWorld(), "docs").waiting.docs).toBe(1);
  });

  it("sends the longest-seated pick away when the seats are full", () => {
    const full = pick(initialWorld(["limits"]), "ci", 3).world;
    const result = pick(full, "export", 3);
    expect([result.steppedDown, result.world.picked]).toEqual(["limits", ["ci", "export"]]);
  });

  it("replaces whoever sat on the seat a row was dropped onto", () => {
    const full = pick(initialWorld(["limits"]), "ci", 3).world;
    const result = seatOn(full, "docs", "ci", 3);
    expect([result.steppedDown, result.world.picked]).toEqual(["ci", ["limits", "docs"]]);
  });
});
