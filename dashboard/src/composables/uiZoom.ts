/** Cmd/Ctrl + "=" / "-" / "0" zoom the dashboard window like a web page,
 * remembered per browser. The desktop app's own menu has no View section,
 * so nothing zoomed before; Electron's zoom roles would also zoom the
 * widget (Chromium zooms per origin, and both windows share it), so the
 * dashboard zooms its own document instead. Only in the desktop app: a
 * browser already zooms with these keys by itself. */
export const ZOOM_STEPS = [0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2] as const;
const STORAGE_KEY = "noisy.layout.zoom";

/** +1 zoom in, -1 zoom out, 0 actual size; null for any other key. */
export function zoomDirection(event: Pick<KeyboardEvent, "key" | "metaKey" | "ctrlKey" | "altKey">): 1 | -1 | 0 | null {
  if (!(event.metaKey || event.ctrlKey) || event.altKey) return null;
  if (event.key === "=" || event.key === "+") return 1;
  if (event.key === "-" || event.key === "_") return -1;
  if (event.key === "0") return 0;
  return null;
}

export function nextZoom(current: number, direction: 1 | -1 | 0): number {
  if (direction === 0) return 1;
  const index = ZOOM_STEPS.findIndex((step) => step >= current - 0.001);
  const at = index === -1 ? ZOOM_STEPS.length - 1 : index;
  return ZOOM_STEPS[Math.min(ZOOM_STEPS.length - 1, Math.max(0, at + direction))];
}

function storedZoom(): number {
  try {
    const saved = Number(localStorage.getItem(STORAGE_KEY));
    return (ZOOM_STEPS as readonly number[]).includes(saved) ? saved : 1;
  } catch { return 1; }
}

/** Apply the remembered zoom to `root` and follow the shortcuts from now on. */
export function startUiZoom(root: HTMLElement = document.documentElement, target: Window = window): void {
  let zoom = storedZoom();
  const apply = () => { root.style.zoom = zoom === 1 ? "" : String(zoom); };
  apply();
  target.addEventListener("keydown", (event) => {
    const direction = zoomDirection(event);
    if (direction === null) return;
    event.preventDefault();
    zoom = nextZoom(zoom, direction);
    apply();
    try { localStorage.setItem(STORAGE_KEY, String(zoom)); } catch { /* session only */ }
  });
}

export const inDesktopApp = (): boolean => /Electron/.test(navigator.userAgent);
