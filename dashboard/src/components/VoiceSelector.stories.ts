import type { Meta, StoryObj } from "@storybook/vue3";
import { FAVOURITE_VOICES_KEY } from "../composables/useFavouriteVoices";
import VoiceSelector from "./VoiceSelector.vue";

const meta: Meta<typeof VoiceSelector> = {
  component: VoiceSelector,
  title: "Dashboard/VoiceSelector",
  decorators: [() => ({ template: '<div style="width:300px;background:#04101a;padding:16px;"><story /></div>' })],
};
export default meta;

/** Collapsed: the VOICE label, current pick and gender in one row —
 *  click to unfold the full grid. */
export const Collapsed: StoryObj<typeof VoiceSelector> = {
  args: { voice: "carina" },
};

/** No voice picked yet (fresh daemon). */
export const NoVoice: StoryObj<typeof VoiceSelector> = {
  args: { voice: "" },
};

/** A long engine label at the narrowest rail: the name ends in an
 *  ellipsis, the arrow stays in the row, the tooltip has the whole label. */
export const LongLabel: StoryObj<typeof VoiceSelector> = {
  args: { voice: "lux", voiceLabels: { lux: "macOS system voice" } },
  decorators: [() => ({ template: '<div style="width:160px;"><story /></div>' })],
};

const starred = (...names: string[]) => () => {
  localStorage.setItem(FAVOURITE_VOICES_KEY, JSON.stringify(names));
  window.dispatchEvent(new StorageEvent("storage", { key: FAVOURITE_VOICES_KEY }));
};
const tall = [() => ({ template: '<div style="width:300px;height:520px;padding:16px;"><story /></div>' })];
const unfold: StoryObj<typeof VoiceSelector>["play"] = ({ canvasElement }) => canvasElement.querySelector<HTMLButtonElement>(".voicecur")?.click();

/** The open list with no favourites: an outlined star waits in every row. */
export const OpenNoFavourites: StoryObj<typeof VoiceSelector> = { args: { voice: "altair" }, decorators: tall, beforeEach: starred(), play: unfold };

/** Favourites first, a line under the last one. A star changes the order from the next opening. */
export const OpenWithFavourites: StoryObj<typeof VoiceSelector> = { args: { voice: "lux" }, decorators: tall, beforeEach: starred("lux", "rex", "luna"), play: unfold };
