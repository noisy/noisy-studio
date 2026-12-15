import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";
import type { Character, DaemonStatus } from "../types";
import { speedFromAngle, traitValueFromAngle } from "./characterMath";
import CharacterReadout from "./CharacterReadout.vue";
import StatusStrip from "./StatusStrip.vue";
import { stateLabel } from "./systemState";

const character: Character = {
  humor: 50,
  honesty: 50,
  verbosity: 0,
  talkative: 100,
  voice: "altair",
  speed: 1.1,
};

describe("CharacterReadout", () => {
  it("shows the speed", () => {
    const wrapper = mount(CharacterReadout, { props: { character } });

    expect(wrapper.find(".sv").text()).toBe("1.10×");
  });

  it("emits the changed trait without changing other character values", async () => {
    const wrapper = mount(CharacterReadout, { props: { character } });
    await wrapper.get('input[aria-label="Humor"]').setValue('80');
    expect(wrapper.emitted('change')).toEqual([[{ humor: 80 }]]);
  });

  it('displays canonical verbosity directly without changing the character', () => {
    const wrapper = mount(CharacterReadout, { props: { character } });
    const slider = wrapper.get('input[aria-label="Verbosity"]');
    expect((slider.element as HTMLInputElement).value).toBe('0');
    expect(slider.attributes('aria-valuetext')).toBe('0 · clicks');
    expect(wrapper.emitted('change')).toBeUndefined();
  });

  it('sends the displayed verbosity unchanged to the backend', async () => {
    const wrapper = mount(CharacterReadout, { props: { character } });
    await wrapper.get('input[aria-label="Verbosity"]').setValue('80');
    expect(wrapper.emitted('change')).toEqual([[{ verbosity: 80 }]]);
    await wrapper.setProps({ character: { ...character, verbosity: 80 } });
    expect(wrapper.get('input[aria-label="Verbosity"]').attributes('aria-valuetext')).toBe('80 · generous');
  });

  it("emits the selected speech rate", async () => {
    const wrapper = mount(CharacterReadout, { props: { character } });
    await wrapper.get('input[aria-label="Speed"]').setValue('1.25');
    expect(wrapper.emitted('change')).toEqual([[{ speed: 1.25 }]]);
  });
});

// The daemon's snapshots (at least one a second) each hand down a new
// character object with the same values; a held slider must not move.
describe("CharacterReadout while a slider is held", () => {
  async function dragTo(label: string, value: string) {
    const wrapper = mount(CharacterReadout, { props: { character } });
    const slider = wrapper.get(`input[aria-label="${label}"]`);
    await slider.trigger("pointerdown");
    (slider.element as HTMLInputElement).value = value;
    await slider.trigger("input");
    return { wrapper, slider: slider.element as HTMLInputElement };
  }

  it.each([["Humor", "80"], ["Speed", "1.3"]])("keeps %s at the dragged value when a snapshot arrives", async (label, value) => {
    const { wrapper, slider } = await dragTo(label, value);
    await wrapper.setProps({ character: { ...character } });
    expect(slider.value).toBe(value);
  });

  it("hands a committed value back to the parent and drops a cancelled drag", async () => {
    const { wrapper, slider } = await dragTo("Speed", "1.3");
    slider.dispatchEvent(new Event("pointercancel", { bubbles: true }));
    await wrapper.vm.$nextTick();
    expect(slider.value).toBe("1.1");
    expect(wrapper.emitted("change")).toBeUndefined();
    await wrapper.get('input[aria-label="Speed"]').setValue("1.25");
    // A parent refusing immediately need not change its prop to undo a drag.
    expect(slider.value).toBe("1.1");
  });

  it("sends the released value once and then shows the daemon's answers", async () => {
    const { wrapper, slider } = await dragTo("Humor", "80");
    await wrapper.setProps({ character: { ...character } });
    // Chromium's order on release: pointerup, then change.
    slider.dispatchEvent(new Event("pointerup", { bubbles: true }));
    slider.dispatchEvent(new Event("change"));
    const shown: string[] = [];
    for (const humor of [80, 60]) {
      await wrapper.setProps({ character: { ...character, humor } });
      shown.push(slider.value);
    }
    expect([wrapper.emitted("change"), shown]).toEqual([[[{ humor: 80 }]], ["80", "60"]]);
  });
});

describe("characterMath", () => {
  it("maps gauge angles across the 280° sweep to 0-100", () => {
    expect(traitValueFromAngle(130)).toBe(0); // arc start
    expect(traitValueFromAngle(270)).toBe(50); // halfway
    expect(traitValueFromAngle(50)).toBe(100); // arc end (130+280 mod 360)
  });

  it("snaps dead-zone angles to the nearest arc end", () => {
    expect(traitValueFromAngle(60)).toBe(100);
    expect(traitValueFromAngle(120)).toBe(0);
  });

  it("maps speed dial angles into the 0.7-1.5 range in 0.05 steps", () => {
    expect(speedFromAngle(145)).toBe(0.7);
    expect(speedFromAngle(270)).toBe(1.1);
    expect(speedFromAngle(35)).toBe(1.5);
  });
});


function status(overrides: Partial<DaemonStatus>): DaemonStatus {
  return {
    listening: true, muted: false, voice_muted: false, recording: false,
    claude_speaking: false, playing_utterance_id: 0,
    api_key_set: true, api_key_hint: "····1234",
    stt_latency_ms: null, tts_latency_ms: null, input_device: "",
    activity: {},
    speaking_agents: [], queued: 0, session_cost_usd: { user: 0.01, claude: 0.02 },
    usage: { stt_seconds: 0, tts_chars: 0 },
    credits_usd: 4.5, mode: "live", tts_mode: "live", end_silence_ms: 800, mic_sensitivity: 50,
    smart_turn: 0, smart_turn_mode: "soft", detection_mode: "auto", ptt_held: false,
    language: "pl", agents: {}, agent_labels: {}, active_agent: null,
    ...overrides,
  };
}

describe("stateLabel", () => {
  it.each([
    [null, true, "OFFLINE"],
    [status({ muted: true }), false, "MUTED"],
    [status({ turn: { state: "idle", playback_active: false, owner: null }, listening: false }), false, "PAUSED"],
    [status({ turn: { state: "handover", playback_active: true, owner: "a1" }, listening: false }), false, "HANDOVER"],
    [status({ turn: { state: "user_speaking", playback_active: false, owner: null }, ptt_held: true }), false, "ON AIR"],
    [status({ listening: false }), false, "SPEAKING"],
    [status({ recording: true }), false, "RECORDING"],
    [status({ detection_mode: "ptt", realtime_agent: "a1" }), false, "LISTENING"],
    [status({ listening: false, claude_speaking: true, turn: { state: "idle", owner: null, playback_active: false } }), false, "IDLE"],
    [status({ listening: false, turn: { state: "future" } as unknown as DaemonStatus["turn"] }), false, "SPEAKING"],
    [status({}), false, "LISTENING"],
  ])("labels %#", (s, offline, expected) => {
    expect(stateLabel(s, offline).label).toBe(expected);
  });
});

describe("StatusStrip", () => {
  it("reads IDLE in the native echo tail, though the legacy fields still say an agent speaks", () => {
    const echoTail = status({
      turn: { state: "idle", playback_active: false, owner: null },
      listening: false, claude_speaking: true, speaking_agents: ["a1"],
    });

    const wrapper = mount(StatusStrip, { props: { status: echoTail, offline: false } });

    expect([wrapper.find(".label").text(), wrapper.find(".det").text()])
      .toEqual(["IDLE", "WAITING FOR ECHO TO FADE"]);
  });

  it("shows total cost and the credits fuel", () => {
    const wrapper = mount(StatusStrip, { props: { status: status({}), offline: false } });

    expect(wrapper.find(".total").text()).toBe("$0.0300");
    expect(wrapper.find(".fuel .frow b").text()).toBe("$4.50");
    expect(wrapper.findAll(".fuelbar i.off").length).toBe(2); // 4.5/5 → 18 of 20 on
  });
});
