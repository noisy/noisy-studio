import { describe, expect, it } from "vitest";
import { partLabel, partStacks } from "./messageParts";
import { messagePartStates } from "./storybook/messagePartStates";
import type { Utterance } from "./types";

const users = (list: Utterance[]) => list.filter((u) => u.role === "user");

describe("partLabel", () => {
  it.each([
    [{}, ""],
    [{ part: 1, final: false }, "Part 1 · continues…"],
    [{ part: 2 }, "Part 2"],
    [{ part: 2, final: true }, "Part 2"],
  ])("labels %j as %j", (fields, label) => {
    expect(partLabel(fields)).toBe(label);
  });
});

describe("partStacks", () => {
  it("leaves a message that is still being spoken as single cards", () => {
    const { Continues } = messagePartStates;

    expect(partStacks(Continues, users(Continues))).toEqual({ stacks: new Map(), folded: new Set() });
  });

  it("waits for the final part to be transcribed before stacking", () => {
    const { FinalPartTranscribing } = messagePartStates;

    expect(partStacks(FinalPartTranscribing, users(FinalPartTranscribing).filter((u) => u.part === 1)).stacks.size).toBe(0);
  });

  it("stacks a finished message at its last part, in part order", () => {
    const { Stacked } = messagePartStates;
    const { stacks, folded } = partStacks(Stacked, [...users(Stacked)].reverse());

    expect([[...stacks].map(([id, parts]) => [id, parts.map((u) => u.part)]), [...folded]]).toEqual([[[3, [1, 2]]], [2]]);
  });

  it("closes a message whose scratched last part is not shown", () => {
    const { LastPartScratched } = messagePartStates;
    const { stacks, folded } = partStacks(LastPartScratched, users(LastPartScratched).filter((u) => u.part === 1));

    expect([[...stacks.keys()], [...folded]]).toEqual([[2], []]);
  });
});
