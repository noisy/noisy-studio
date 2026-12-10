import type { Meta, StoryObj } from "@storybook/vue3";
import "../styles/dashboard.css";
import RealtimeToggle from "./RealtimeToggle.vue";

const meta: Meta<typeof RealtimeToggle> = {
  component: RealtimeToggle,
  title: "Dashboard/RealtimeToggle",
  render: (args) => ({
    components: { RealtimeToggle },
    setup: () => ({ args }),
    // A railbox in the conversation's rail at its default width (260 px: 239 px of content).
    template: `<main class="hud" style="width:239px;height:auto;max-width:100%;padding:24px;box-sizing:content-box"><section class="railbox"><RealtimeToggle v-bind="args" /></section></main>`,
  }),
};
export default meta;

const METER = { contextTokens: 23_400, contextLimitTokens: 128_000, minutes: 4.2, costUsd: 0.34 };

/** No session here: one click starts one and it takes the mic (others wait parked). */
export const Idle: StoryObj<typeof RealtimeToggle> = { args: { here: false, disabled: false } };

/** This conversation's session hears the mic: the plate is lit, the button ends it, and
 * the meter shows how full the model's context is (an estimate: the provider reports no usage). */
export const LiveHere: StoryObj<typeof RealtimeToggle> = { args: { here: true, disabled: false, meter: METER } };

/** Live for a while: past 75% the meter turns amber - the start is about to be forgotten. */
export const ContextNearlyFull: StoryObj<typeof RealtimeToggle> = {
  args: { here: true, disabled: false, meter: { contextTokens: 104_000, contextLimitTokens: 128_000, minutes: 61.5, costUsd: 4.92 } },
};

/** Just started: the first numbers are a moment away, so who answers holds the slot. */
export const LiveBeforeFirstReport: StoryObj<typeof RealtimeToggle> = { args: { here: true, disabled: false, meter: null } };

/** Unused for a while: the last minute counts down in amber with Keep open (a chime played too). */
export const ClosingSoon: StoryObj<typeof RealtimeToggle> = { args: { here: true, disabled: false, meter: METER, closingIn: 42 } };

/** The mic is on another conversation: this session waits parked - answers wait here. */
export const Parked: StoryObj<typeof RealtimeToggle> = { args: { here: true, parked: true, disabled: false, meter: METER } };

/** Parked and unused: it closes in its last minute unless resumed or kept open. */
export const ParkedClosingSoon: StoryObj<typeof RealtimeToggle> = {
  args: { here: true, parked: true, disabled: false, meter: METER, closingIn: 9 },
};

/** The voice service is offline: nothing to start. */
export const Offline: StoryObj<typeof RealtimeToggle> = { args: { here: false, disabled: true } };

/** The narrowest rail (180 px: 159 px of content): the meter's minutes read "61.5m" and the
 * parked line gives way so End stays - nothing leaves the fixed slot. */
export const AtNarrowestRail: StoryObj<typeof RealtimeToggle> = {
  render: () => ({
    components: { RealtimeToggle },
    setup: () => ({ full: { contextTokens: 104_000, contextLimitTokens: 128_000, minutes: 61.5, costUsd: 4.92 } }),
    template: `<main class="hud" style="height:auto;flex-direction:row;gap:24px;padding:24px">
      <section class="railbox" style="width:159px"><RealtimeToggle :here="true" :disabled="false" :meter="full" /></section>
      <section class="railbox" style="width:159px"><RealtimeToggle :here="true" :parked="true" :disabled="false" /></section>
    </main>`,
  }),
};

/** Click the meter: what fills the real-time model's window - instructions, the history it
 * started from, each brief by title (Forget takes one back), and the talk since. */
export const ContextBreakdown: StoryObj<typeof RealtimeToggle> = {
  args: { here: true, disabled: false, meter: { contextTokens: 9_000, contextLimitTokens: 128_000, minutes: 3, costUsd: 0.24, parts: [
    { kind: "instructions", tokens: 900 }, { kind: "history", tokens: 2_100 },
    { kind: "brief", id: "brief_1", title: "Prawy panel - integracja real-time", tokens: 1_600 },
    { kind: "brief", id: "brief_2", title: "Hooki i wybudzanie", tokens: 1_000 }, { kind: "talk", tokens: 3_400 },
  ] } },
};
