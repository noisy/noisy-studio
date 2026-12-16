import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";
import { nextTick } from "vue";
import { FAVOURITE_VOICES_KEY, useFavouriteVoices } from "../composables/useFavouriteVoices";
import VoiceSelector from "./VoiceSelector.vue";

beforeEach(() => {
  localStorage.clear();
  window.dispatchEvent(new StorageEvent("storage", { key: null })); // every test starts with no favourites
});

describe("VoiceSelector", () => {
  it("returns keyboard focus to the trigger when Escape closes the options", async () => {
    const wrapper = mount(VoiceSelector, { props: { voice: "rex" }, attachTo: document.body });
    await wrapper.get(".voicecur").trigger("click");
    await wrapper.get(".voicelist .row").trigger("keydown", { key: "Escape" });
    expect(document.activeElement).toBe(wrapper.get(".voicecur").element);
    expect(wrapper.find(".voicelist").exists()).toBe(false);
    wrapper.unmount();
  });
  it("shows the current voice uppercase, without a gender label", () => {
    const wrapper = mount(VoiceSelector, { props: { voice: "altair" } });

    expect(wrapper.find(".vname").text()).toBe("ALTAIR");
    expect(wrapper.find(".vg").exists()).toBe(false); // gender dropped — the face says it
    expect(wrapper.find(".voicelist").exists()).toBe(false); // collapsed
  });

  it("picking a voice from the grid emits it and closes the grid", async () => {
    const wrapper = mount(VoiceSelector, { props: { voice: "altair" } });

    await wrapper.find(".voicecur").trigger("click");
    const rex = wrapper.findAll(".voicelist .row").find((b) => b.find(".name").text() === "REX")!;
    await rex.trigger("click");

    expect(wrapper.emitted("change")).toEqual([["rex"]]);
    expect(wrapper.find(".voicelist").exists()).toBe(false); // list closes
  });

  it("re-picking the current voice closes without emitting", async () => {
    const wrapper = mount(VoiceSelector, { props: { voice: "rex" } });

    await wrapper.find(".voicecur").trigger("click");
    const rex = wrapper.findAll(".voicelist .row").find((b) => b.find(".name").text() === "REX")!;
    await rex.trigger("click");

    expect(wrapper.emitted("change")).toBeUndefined();
  });
});

it('uses the active provider voice label without changing portrait identity', () => {
  const wrapper = mount(VoiceSelector, {props:{voice:'lux',voiceLabels:{lux:'Sarah · US'}}});
  expect({ name: wrapper.find('.vname').text(), title: wrapper.find('.voicecur').attributes('title') })
    .toEqual({ name: 'SARAH · US', title: 'Voice: Sarah · US' });
  wrapper.unmount();
});

describe("favourite voices", () => {
  const names = (wrapper: ReturnType<typeof mount>) => wrapper.findAll(".voicelist .name").map(name => name.text());
  const star = (wrapper: ReturnType<typeof mount>, name: string) => wrapper.get(`[aria-label="Favourite: ${name}"]`);

  it("puts the starred voices first from the next opening, and keeps them for the next visit", async () => {
    const wrapper = mount(VoiceSelector, { props: { voice: "altair" } });
    await wrapper.get(".voicecur").trigger("click");
    const before = names(wrapper);
    await star(wrapper, before.at(-1)!.toLowerCase()).trigger("click");
    await star(wrapper, before.at(-3)!.toLowerCase()).trigger("click");
    // Nothing moves from under the pointer, and the voice itself is not changed.
    expect([names(wrapper), wrapper.emitted("change"), wrapper.find(".voicelist").exists()]).toEqual([before, undefined, true]);

    await wrapper.get(".voicecur").trigger("click");
    await wrapper.get(".voicecur").trigger("click");
    expect(names(wrapper)).toEqual([before.at(-3), before.at(-1), ...before.filter(name => name !== before.at(-1) && name !== before.at(-3))]);
    expect(wrapper.findAll(".option.last-favourite .name").map(name => name.text())).toEqual([before.at(-1)]);
    expect(JSON.parse(localStorage.getItem(FAVOURITE_VOICES_KEY)!)).toEqual([before.at(-1)!.toLowerCase(), before.at(-3)!.toLowerCase()]);
  });

  it("takes a star off again, and says which are on", async () => {
    const wrapper = mount(VoiceSelector, { props: { voice: "altair" } });
    await wrapper.get(".voicecur").trigger("click");
    const states = [];
    for (let i = 0; i < 2; i++) {
      await star(wrapper, "rex").trigger("click");
      states.push(star(wrapper, "rex").attributes("aria-pressed"));
    }
    expect([states, useFavouriteVoices().favourites.value]).toEqual([["true", "false"], []]);
  });

  it("follows another window, and survives a broken or foreign saved value", async () => {
    const { favourites } = useFavouriteVoices();
    const seen = [];
    for (const saved of ['["rex"]', "{broken", '{"rex":true}', '["rex",7]']) {
      localStorage.setItem(FAVOURITE_VOICES_KEY, saved);
      window.dispatchEvent(new StorageEvent("storage", { key: FAVOURITE_VOICES_KEY }));
      await nextTick();
      seen.push(favourites.value);
    }
    expect(seen).toEqual([["rex"], [], [], ["rex"]]);
  });
});
