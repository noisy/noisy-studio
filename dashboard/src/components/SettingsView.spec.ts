import { mount } from "@vue/test-utils";
import { describe, expect, it, vi } from "vitest";
import { ref } from "vue";
import SettingsView from "./SettingsView.vue";

// Key terms read the daemon's state themselves; no daemon here.
vi.mock("../composables/useDaemonState", () => ({ useDaemonState: () => ({ status: ref(null), intents: { hasPrefix: () => false } }) }));

describe("SettingsView", () => {
  it("shows the key as a masked form field plus the pricing/link guidance", async () => {
    const wrapper = mount(SettingsView, { props: { apiKeyHint: "····kRc9" } });
    await wrapper.findAll(".tabbtn").find((b) => b.text() === "System")!.trigger("click");

    const stored = wrapper.find(".keyinput.stored");
    expect((stored.element as HTMLInputElement).value).toContain("kRc9");
    expect((stored.element as HTMLInputElement).value).toContain("••••");
    expect(wrapper.text()).toContain("$0.10 per hour of audio");
    const links = wrapper.findAll("a").map((a) => a.attributes("href"));
    expect(links).toContain("https://console.x.ai");
    expect(links).toContain("https://x.ai/api");
  });

  it("emits save with the entered key and hides the input again", async () => {
    const wrapper = mount(SettingsView, { props: { apiKeyHint: "····kRc9" } });
    await wrapper.findAll(".tabbtn").find((b) => b.text() === "System")!.trigger("click");

    await wrapper.find(".btn").trigger("click"); // REPLACE
    await wrapper.find("input.keyinput").setValue("xai-new-key-123");
    await wrapper.find("input.keyinput").trigger("keyup.enter");

    expect(wrapper.emitted("save")).toEqual([["xai-new-key-123"]]);
    // Back to the readonly masked field — the editable input is gone.
    expect(wrapper.find(".keyinput.stored").exists()).toBe(true);
    expect(wrapper.findAll("input.keyinput")).toHaveLength(1);
  });

  it("rejects obviously-not-a-key input without emitting", async () => {
    const wrapper = mount(SettingsView, { props: { apiKeyHint: "" } });
    await wrapper.findAll(".tabbtn").find((b) => b.text() === "System")!.trigger("click");

    await wrapper.find(".btn").trigger("click");
    await wrapper.find("input.keyinput").setValue("abc");
    await wrapper.find("input.keyinput").trigger("keyup.enter");

    expect(wrapper.emitted("save")).toBeUndefined();
  });

  it("offers native microphones without browser audio choices", async () => {
    const closed = mount(SettingsView, { props: { apiKeyHint: "····kRc9" } });
    await closed.findAll(".tabbtn").find((b) => b.text() === "Audio")!.trigger("click");
    expect(closed.find('option[value="browser"]').exists()).toBe(false);

  });

  it("moves the keys to a Hotkeys tab and keeps a pointer in Audio (#104)", async () => {
    const w = mount(SettingsView, {
      props: { apiKeyHint: "····kRc9", hotkeys: { configured: true, permission: "missing", armed: false, stored: { hold: "F8" }, problems: {} } },
    });
    await w.findAll(".tabbtn").find((b) => b.text() === "Audio")!.trigger("click");
    expect(w.find("select[aria-label='Hold-to-talk key']").exists()).toBe(false);
    await w.find(".linkbtn").trigger("click");
    expect(w.find(".hotkeys").exists()).toBe(true);
    expect(w.find(".gate").exists()).toBe(true);           // locked: permission missing
    await w.find(".gate button").trigger("click");
    expect(w.emitted("grantHotkeys")).toHaveLength(1);
  });

  it("offers the dictate key with its Accessibility gate in the Hotkeys tab", async () => {
    const w = mount(SettingsView, {
      props: {
        apiKeyHint: "····kRc9",
        hotkeys: { configured: true, permission: "granted", armed: true, stored: { dictate: "F13" }, problems: {} },
        dictation: { permission: "missing", active: false },
      },
    });
    await w.findAll(".tabbtn").find((b) => b.text() === "Hotkeys")!.trigger("click");
    expect(w.find(".card.dictate kbd").text()).toBe("F13");
    await w.find(".card.dictate .gate button").trigger("click");
    expect(w.emitted("grantDictation")).toHaveLength(1);
  });

  it("opens the experimental Stage from the Appearance tab", async () => {
    const wrapper = mount(SettingsView, { props: { apiKeyHint: "" } });
    await wrapper.findAll(".tabbtn").find((b) => b.text() === "Appearance")!.trigger("click");
    await wrapper.findAll("button").find((b) => b.text() === "Open Stage ↗")!.trigger("click");
    expect(wrapper.emitted("openStage")).toHaveLength(1);
  });
});

it("shows a replacement key refusal beside the masked field", async () => {
  const wrapper = mount(SettingsView, { props: { apiKeyHint: "configured", keyError: "Verification failed" } });
  await wrapper.findAll(".tabbtn").find(b => b.text() === "System")!.trigger("click");
  expect(wrapper.get('[role="alert"]').text()).toBe("Verification failed");
  wrapper.unmount();
});
