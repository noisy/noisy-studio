import { describe, expect, it } from "vitest";
import { initialWorld, stageWorld } from "./fixtures";
import { bringOnStage, heardBecause, heardViaMicOnly, hears, leaveStage, moveMic, newMessage, nextClip, offStage, openConversation, pick, seatOn, setMode, stageBadges, unpick } from "./model";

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

describe("D: Focus | Stage | ADHD", () => {
  it("hears the stage and the mic's conversation in Stage", () => {
    expect(heard(stageWorld({ open: "docs" }))).toEqual(["release", "limits", "docs"]);
  });

  it("hears only the mic's conversation in Focus, and keeps the stage for later", () => {
    const focus = setMode(stageWorld(), "focus");
    expect([heard(focus), heard(setMode(focus, "stage"))]).toEqual([["release"], ["release", "limits"]]);
  });

  it("opens a conversation off stage without putting it on stage: the mic is why it is heard", () => {
    const world = openConversation(stageWorld(), "ci");
    expect([world.stage, heardBecause(world, "ci"), world.queue.map((clip) => clip.from)]).toEqual([["release", "limits"], "mic", ["limits", "ci", "ci"]]);
  });

  it("parks the opened conversation's line again when you open another one", () => {
    const world = openConversation(stageWorld({ open: "ci" }), "release");
    expect([world.queue.map((clip) => clip.from), world.waiting.ci]).toEqual([["limits"], 2]);
  });

  it("brings the mic's own conversation on stage, so it stays heard after the mic moves on", () => {
    const world = openConversation(bringOnStage(stageWorld({ open: "ci" }), "ci"), "release");
    expect([heardBecause(world, "ci"), world.stage]).toEqual(["stage", ["release", "limits", "ci"]]);
  });

  it("keeps a conversation that leaves the stage heard while the mic is on it", () => {
    expect(heardBecause(leaveStage(stageWorld(), "release"), "release")).toBe("mic");
  });

  it("never brings a hand-muted conversation on stage", () => {
    expect(bringOnStage(stageWorld(), "copy").stage).toEqual(["release", "limits"]);
  });

  it("counts the badges that do not fit but never hides the mic's", () => {
    const world = stageWorld({ stage: ["release", "limits", "docs", "ci"], open: "ci" });
    expect(stageBadges(world, 3)).toEqual({ shown: ["release", "ci"], more: ["limits", "docs"] });
  });

  it("offers every conversation not on stage, in list order", () => {
    expect(offStage(stageWorld(), ["release", "uploads", "limits", "docs"])).toEqual(["uploads", "docs"]);
  });

  it("names the conversation heard only via the mic, and only while the middle mode is on", () => {
    const opened = stageWorld({ open: "ci" });
    expect([heardViaMicOnly(opened), heardViaMicOnly(stageWorld()), heardViaMicOnly(setMode(opened, "focus"))]).toEqual(["ci", null, null]);
  });
});
