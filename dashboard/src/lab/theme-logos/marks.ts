/** Lab/ThemeLogos: the app's mark in each built-in theme's colours, a
 *  proposal for the day a theme carries its own app icon (see README.md).
 *  Nothing here ships: the app keeps desktop/build/icon.svg. */
import type { BaseId } from "../../theme/bases";

/** A tile (one colour, or a diagonal gradient) and the four bars. */
export interface MarkColors { tile: string; tileTo?: string; bars: string }

export const MARKS: Record<BaseId, { app: MarkColors; dev: MarkColors }> = {
  classic: { app: { tile: "#263448", bars: "#b8cff3" }, dev: { tile: "#493a27", bars: "#edc995" } },
  lift: { app: { tile: "#4fd0e6", tileTo: "#f58bd0", bars: "#141519" }, dev: { tile: "#ffd54a", tileTo: "#ffa63d", bars: "#1c1508" } },
  hearth: { app: { tile: "#f19ac4", tileTo: "#b23c79", bars: "#fbf3e8" }, dev: { tile: "#f4b54a", tileTo: "#d98d2b", bars: "#2a211b" } },
  tide: { app: { tile: "#5ad8e8", tileTo: "#2a7f9e", bars: "#0c1820" }, dev: { tile: "#ffbe55", tileTo: "#e8892c", bars: "#0c1820" } },
  signal: { app: { tile: "#c6f432", bars: "#0b0c10" }, dev: { tile: "#ffb31f", bars: "#0b0c10" } },
  daylight: { app: { tile: "#2f7be0", tileTo: "#1d55a8", bars: "#ffffff" }, dev: { tile: "#f0b640", tileTo: "#d98a1f", bars: "#2b1a00" } },
};
