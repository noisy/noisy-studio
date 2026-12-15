import { mount } from "@vue/test-utils";
import { expect, it } from "vitest";
import { waits } from "../storybook/waitingForUser.fixture";
import WaitingForUserCard from "./WaitingForUserCard.vue";

const WAITS = waits();

it("shows the question, its choices as numbered in the agent's window, and how long it waits", () => {
  const card = mount(WaitingForUserCard, { props: { wait: { ...WAITS.question, more: 2 } } });

  expect(card.get("header").text()).toBe("?Asks you4m");
  expect(card.get(".ask").text()).toBe("Where should the retry queue live?");
  expect(card.findAll("li").map((li) => li.text())).toEqual(["1 SQLite file", "2 Redis", "3 In memory"]);
  expect(card.text()).toContain("+2 more questions");
  expect(card.findAll("button")).toHaveLength(0); // it cannot answer, so nothing looks clickable
});

it("says that an approved command may still be running, because approving sends no event", () => {
  const card = mount(WaitingForUserCard, { props: { wait: WAITS.permission } });

  expect([card.get("strong").text(), card.get(".ask").text()]).toEqual(["Needs your permission", "Bash · git push origin retry-queue"]);
  expect(card.get(".hint").text()).toContain("If you already have, this clears when the command ends.");
});

it("still says a question waits when its text is unknown", () => {
  const card = mount(WaitingForUserCard, { props: { wait: { ...WAITS.question, text: "", options: [] } } });

  expect([card.get("strong").text(), card.find(".ask").exists()]).toEqual(["Asks you a question", false]);
});
