import { expect, it } from "vitest";
import cases from "../../../tests/fixtures/utterance-status.json";
import { statusAllows, statusToState } from "./chat";

it.each(cases)("decodes $role $status ($status_code) like the daemon", (card) => {
  if (card.role !== "user" && card.role !== "claude") throw new Error(card.role);
  expect(statusToState(card.role, card)).toBe(card.expected);
});

it("checks cancellation and replay against the code", () => {
  expect(statusAllows("user", { status: "ready", status_coded_text: "ready", status_code: "delivered" }, "CANCEL")).toBe(false);
  expect(statusAllows("claude", { status: "queued", status_coded_text: "queued", status_code: "played" }, "REPLAY")).toBe(true);
});
