import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import KeyTermsSettings from "./KeyTermsSettings.vue";
import { setSettings } from "../api/client";
import type { DaemonStatus } from "../types";

const status = ref<Partial<DaemonStatus> | null>(null);
vi.mock("../composables/useDaemonState", () => ({ useDaemonState: () => ({ status }) }));
vi.mock("../api/client", () => ({ setSettings: vi.fn(async () => {}) }));
const saved = vi.mocked(setSettings);
const box = (w: ReturnType<typeof mount>) => w.get("textarea").element as HTMLTextAreaElement;
const saveButton = (w: ReturnType<typeof mount>) => w.get("button");

describe("KeyTermsSettings", () => {
  beforeEach(() => { saved.mockClear(); status.value = { keyterms: ["merge request", "Kubernetes"] }; });

  it("shows the saved terms one per line, with nothing to save yet", () => {
    const w = mount(KeyTermsSettings);

    expect([box(w).value, w.get(".count").text(), saveButton(w).attributes("disabled")]).toEqual(["merge request\nKubernetes", "2 of 100", ""]);
  });

  it("saves the edited list without blank lines or stray spaces", async () => {
    const w = mount(KeyTermsSettings);
    await w.get("textarea").setValue("merge request\n\n  Kubernetes \nNoisy Studio\n");
    await saveButton(w).trigger("click");
    await flushPromises();

    expect([saved.mock.calls, saveButton(w).attributes("disabled")]).toEqual([[[{ keyterms: ["merge request", "Kubernetes", "Noisy Studio"] }]], ""]);
  });

  it("never rewrites the box from a poll while you edit", async () => {
    const w = mount(KeyTermsSettings);
    await w.get("textarea").setValue("Kubernetes\nCodex");
    status.value = { keyterms: ["merge request", "Kubernetes"] };
    await w.vm.$nextTick();

    expect(box(w).value).toBe("Kubernetes\nCodex");
  });

  it("says which lines will not be kept", async () => {
    const w = mount(KeyTermsSettings);
    await w.get("textarea").setValue(`Kubernetes\nkubernetes\n${"x".repeat(51)}`);

    expect(w.findAll(".notice").map((n) => n.text())).toEqual([
      `Over 50 characters, so not kept: ${"x".repeat(51)}`,
      "Already on the list, kept once: kubernetes",
    ]);
  });

  it("keeps the list and says so when saving fails", async () => {
    saved.mockRejectedValueOnce(new Error("HTTP 500"));
    const w = mount(KeyTermsSettings);
    await w.get("textarea").setValue("Kubernetes");
    await saveButton(w).trigger("click");
    await flushPromises();

    expect([box(w).value, w.get('[role="alert"]').text()]).toEqual(["Kubernetes", "Not saved - the voice service did not answer. Your list is kept; save it again."]);
  });
});
