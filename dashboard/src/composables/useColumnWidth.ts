import { ref } from "vue";

/** A user-resizable column: its limits, keyboard step and where the width is remembered. */
export interface ColumnWidthSpec { min: number; max: number; default: number; step: number; storageKey: string }

/** The conversation list, left of the conversation. */
export const LEFT_COLUMN_WIDTH = { min: 220, max: 560, default: 268, step: 16, storageKey: "noisy.layout.leftColumnPx" } as const;
/** The conversation's rail, right of the log (voice, real-time, tasks, settings, turn history). */
export const RAIL_WIDTH = { min: 180, max: 460, default: 260, step: 16, storageKey: "noisy.layout.railPx" } as const;

export function clampColumnWidth(px: number, spec: ColumnWidthSpec): number {
  return Math.round(Math.min(spec.max, Math.max(spec.min, px)));
}

function storedWidth(spec: ColumnWidthSpec): number {
  try {
    const saved = Number(localStorage.getItem(spec.storageKey));
    return saved ? clampColumnWidth(saved, spec) : spec.default;
  } catch { return spec.default; }
}

/** The column's width, clamped and remembered per browser. */
export function useColumnWidth(spec: ColumnWidthSpec) {
  const width = ref(storedWidth(spec));
  function set(px: number) {
    width.value = clampColumnWidth(px, spec);
    try { localStorage.setItem(spec.storageKey, String(width.value)); } catch { /* session only */ }
  }
  return { width, set, reset: () => set(spec.default) };
}
