/* Command + "=" / "-" / "0" zoom the app like a web page, as in browsers and
 * VS Code on the Mac. (Control was tried on 2026-12-10, believing the others
 * used it; they use Command, so it went back - Krzysztof, 2026-12-11.)
 * The dashboard and the widget zoom together: the level is set
 * on every attached window. Native zoom also resizes the layout viewport, so
 * a zoomed-out dashboard still fills its window (a CSS zoom on the page left
 * dead space at the bottom). The level is remembered in the profile. */
const ZOOM_STEPS = [0.67, 0.75, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2];

/** +1 larger, -1 smaller, 0 actual size; null for any other input. */
function zoomDirection(input) {
  if (input.type !== "keyDown" || !input.meta || input.control || input.alt) return null;
  if (input.key === "=" || input.key === "+") return 1;
  if (input.key === "-" || input.key === "_") return -1;
  if (input.key === "0") return 0;
  return null;
}

function nextZoom(current, direction) {
  if (direction === 0) return 1;
  const index = ZOOM_STEPS.findIndex((step) => step >= current - 0.001);
  const at = index === -1 ? ZOOM_STEPS.length - 1 : index;
  return ZOOM_STEPS[Math.min(ZOOM_STEPS.length - 1, Math.max(0, at + direction))];
}

function createZoom({ file, fs = require("node:fs") }) {
  const windows = new Set();
  let factor = 1;
  try {
    const saved = Number(JSON.parse(fs.readFileSync(file, "utf8")).zoom);
    if (ZOOM_STEPS.includes(saved)) factor = saved;
  } catch { /* first run, or an unreadable file: actual size */ }

  function setAll() {
    for (const contents of windows) if (!contents.isDestroyed()) contents.setZoomFactor(factor);
  }

  /** Follow the shortcut in this window and keep it at the shared level (also after reloads). */
  function attach(contents) {
    windows.add(contents);
    contents.on("destroyed", () => windows.delete(contents));
    contents.on("did-finish-load", () => contents.setZoomFactor(factor));
    contents.on("before-input-event", (event, input) => {
      const direction = zoomDirection(input);
      if (direction === null) return;
      event.preventDefault();
      factor = nextZoom(factor, direction);
      setAll();
      try { fs.writeFileSync(file, JSON.stringify({ zoom: factor })); } catch { /* this session only */ }
    });
  }

  return { attach, factor: () => factor };
}

module.exports = { ZOOM_STEPS, zoomDirection, nextZoom, createZoom };
