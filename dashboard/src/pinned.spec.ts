import { describe, expect, it } from "vitest";
import { changedPins, heardViaMicOnly, pinBadges, pinDropPlace, pinCandidates, pinFace, pinnedAgents, previewPin } from "./pinned";
import type { DaemonStatus } from "./types";

const status = (patch: Partial<DaemonStatus>) => ({
  agents: { a: 1, b: 2, c: 3, d: 4 }, agent_labels: {}, active_agent: "a", listening_mode: "pinned",
  agents_meta: Object.fromEntries(["a", "b", "c", "d"].map((name, index) => [name, { label: `Thread ${name}`, online: true, activated_at: index, offline_since: null, project: "atlas" }])),
  ...patch,
}) as unknown as DaemonStatus;

describe("pinned", () => {
  it("lists the pins that have a row, oldest pin first", () => {
    expect(pinnedAgents(status({ pinned_agents: ["c", "gone", "b"] }))).toEqual(["c", "b"]);
  });

  it("shows nothing for an ended session, pinned or not, unless it was restored to its project", () => {
    const world = status({ pinned_agents: ["b", "c"] });
    world.agents_meta!.b = { ...world.agents_meta!.b, online: false };
    world.agents_meta!.c = { ...world.agents_meta!.c, online: false, kept: true };
    world.agents_meta!.d = { ...world.agents_meta!.d, online: false };

    expect([pinnedAgents(world), pinCandidates(world)]).toEqual([["c"], ["a"]]);
  });

  it("names the conversation heard only via the mic: not a pinned one, not a muted one", () => {
    expect([
      heardViaMicOnly(status({ pinned_agents: ["b"] })),
      heardViaMicOnly(status({ pinned_agents: ["a"] })),
      heardViaMicOnly(status({ muted_agents: ["a"] })),
      heardViaMicOnly(status({ active_agent: null })),
      heardViaMicOnly(status({ pinned_agents: ["b"], listening_mode: "focus" })),
      heardViaMicOnly(status({ pinned_agents: ["b"], listening_mode: "adhd" })),
    ]).toEqual(["a", null, null, null, null, null]);
  });

  it("caps the badges and never hides the mic's", () => {
    expect([pinBadges(["a", "b"], "a", 3), pinBadges(["b", "c", "d", "a"], "a", 3)]).toEqual([
      { shown: ["a", "b"], more: [] },
      { shown: ["b", "a"], more: ["c", "d"] },
    ]);
  });

  it("offers every conversation that is not pinned, in list order", () => {
    expect(pinCandidates(status({ pinned_agents: ["b"] }))).toEqual(["a", "c", "d"]);
  });

  it("draws a face: two initials, the label and the project", () => {
    const named = status({});
    named.agents_meta!.a.label = "release-notes";
    named.agents_meta!.b.label = "Docs";

    expect([pinFace(named, "a"), pinFace(named, "b").initials]).toEqual([
      { name: "a", label: "release-notes", initials: "RN", project: "atlas" }, "DO"]);
  });

  it("previews a pin as heard and an unpin as waiting, except under the mic or a hand mute", () => {
    const now = status({ pinned_agents: ["b"], silenced_agents: ["c", "d"], muted_agents: ["d"] });

    expect([
      previewPin(now, "c", true),
      previewPin(now, "b", false),
      previewPin({ ...now, pinned_agents: ["a", "b"] }, "a", false),
      previewPin(now, "d", true),
      previewPin({ ...now, listening_mode: "focus" }, "c", true),
    ]).toEqual([
      { pinned_agents: ["b", "c"], silenced_agents: ["d"] },
      { pinned_agents: [], silenced_agents: ["b", "c", "d"] },
      { pinned_agents: ["b"], silenced_agents: ["c", "d"] },
      { pinned_agents: ["b", "d"] },
      { pinned_agents: ["b", "c"] },
    ]);
  });
});

// The same moves as tests/unit/test_pinned_mode.py: the preview must show what the daemon will say.
it("puts pins in order by the daemon's own rule", () => {
  const moves: [string, string | null | undefined][] = [["d", "b"], ["d", null], ["a", "c"], ["b", undefined], ["b", "gone"], ["c", "c"]];
  let pins = ["b", "c", "d"];
  expect(moves.map(([name, before]) => (pins = changedPins(pins, name, true, before)).join(""))).toEqual(["dbc", "bcd", "bacd", "bacd", "acdb", "adbc"]);
});

it("drops a row in the target's place", () => {
  const rows = ["a", "b", "c"];
  expect([pinDropPlace(rows, "c", "a"), pinDropPlace(rows, "a", "b"), pinDropPlace(rows, "a", "c"), pinDropPlace(rows, "new", "b")]).toEqual(["a", "c", null, "b"]);
});
