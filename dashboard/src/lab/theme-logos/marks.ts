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
  velvet: { app: { tile: "#e8b0d4", tileTo: "#9ccfd8", bars: "#191724" }, dev: { tile: "#f6c177", tileTo: "#e39a5c", bars: "#191724" } },
  fjord: { app: { tile: "#98d3e4", tileTo: "#5e81ac", bars: "#242933" }, dev: { tile: "#ebcb8b", tileTo: "#d08770", bars: "#242933" } },
  grove: { app: { tile: "#97d6cd", tileTo: "#5c8f88", bars: "#1e2427" }, dev: { tile: "#e2ad69", tileTo: "#c4884a", bars: "#1e2427" } },
  inkwell: { app: { tile: "#dcd7ba", tileTo: "#97b8f0", bars: "#16161d" }, dev: { tile: "#e6ad6a", tileTo: "#c98a4a", bars: "#16161d" } },
  porcelain: { app: { tile: "#0055ba", tileTo: "#003d87", bars: "#ffffff" }, dev: { tile: "#f0b640", tileTo: "#d98a1f", bars: "#2b1a00" } },
  linen: { app: { tile: "#923870", tileTo: "#286983", bars: "#fffaf3" }, dev: { tile: "#f0b640", tileTo: "#d98a1f", bars: "#2b1a00" } },
  vellum: { app: { tile: "#075f59", tileTo: "#100f0f", bars: "#fffcf0" }, dev: { tile: "#f0b640", tileTo: "#d98a1f", bars: "#2b1a00" } },
};
