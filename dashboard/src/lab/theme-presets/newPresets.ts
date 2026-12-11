/** Lab/ThemePresets: the seven presets proposed on 2026-12-11, and the
 *  palette each one was adapted from (credits and licences in README.md). */
import type { BaseId } from "../../theme/bases";

export const NEW_PRESET_IDS = ["velvet", "fjord", "grove", "inkwell", "porcelain", "linen", "vellum"] as const satisfies readonly BaseId[];
export type NewPresetId = (typeof NEW_PRESET_IDS)[number];

export const INSPIRATION: Record<NewPresetId, string> = {
  velvet: "Rosé Pine",
  fjord: "Nord",
  grove: "Everforest",
  inkwell: "Kanagawa",
  porcelain: "GitHub Primer",
  linen: "Rosé Pine Dawn",
  vellum: "Flexoki",
};
