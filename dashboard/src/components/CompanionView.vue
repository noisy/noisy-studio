<script setup lang="ts">
/** The companion (#28) wired to the live daemon.
 *
 * Served at /companion, meant to be opened as its own small window and
 * parked over the editor. The browser cannot make a window transparent or
 * pin it above other apps - that needs the native shell - but everything
 * below it is real: the same feed, the same portrait, the same rails, fed
 * by the daemon instead of Storybook fixtures.
 */
import { ref } from "vue";
import "../styles/companion-window.css";
import Companion from "./Companion.vue";
import { useDaemonState } from "../composables/useDaemonState";
import { useCompanionModel } from "../composables/useCompanionModel";
import { useMicStream } from "../composables/useMicStream";
import { useDocumentPip } from "../composables/useDocumentPip";

const daemon = useDaemonState();
const model = useCompanionModel(daemon);
const { level } = useMicStream();

/* Document Picture-in-Picture: the only way a browser gets a genuinely
 * always-on-top window. It hosts real DOM, so the live component moves into
 * it - no second render, no duplicated state. Chrome only, and only from a
 * click: browsers refuse to spawn a floating window without a user gesture.
 *
 * Styles do NOT follow the DOM into that window, so every stylesheet has to
 * be copied across by hand. Miss this and the widget arrives unstyled.
 */
// A native shell can ask for a see-through page: /companion?transparent=1
if (new URLSearchParams(window.location.search).has("transparent")) {
  document.body.classList.add("companion-transparent");
}

/* Inside the desktop app the window IS the floating widget, so the button
 * that pops one out has nothing to do - it would open a picture-in-picture
 * copy of a window that already floats. */
const nativeShell =
  typeof navigator !== "undefined" && navigator.userAgent.includes("Electron");

// Native hover comes from the shell's cursor watcher. Browser previews use
// the window element's :hover state, so hovering the backdrop reveals nothing.
const host = ref<HTMLElement | null>(null);
const anchor = ref<HTMLElement | null>(null);
const { supported: pipSupported, open: pipOpen, popOut } = useDocumentPip(host, anchor);
</script>

<template>
  <div ref="anchor" class="companion-window">
    <div ref="host" class="companion-host">
      <Companion
        draggable
        v-bind="model"
        :max-height="220"
        :level="level"
        @select="daemon.selectAgent"
      />
    </div>
    <button
      v-if="pipSupported && !pipOpen && !nativeShell"
      class="pop-out"
      aria-label="Float above every window"
      title="Float above every window"
      @click="popOut"
    >
      ↗
    </button>
  </div>
</template>

<style>
/* Transparent-mode styling lives in Companion.vue, next to the component
   it dresses, so Storybook can show it too. */
html,
body,
#app {
  margin: 0;
  height: 100%;
}
</style>

<style scoped>
/* Everything ABOVE the title bar's lower edge drags the window.
 *
 * The bar does not touch the window's top edge - the window has its own
 * padding - so there was a strip of dead pixels exactly where a hand
 * naturally goes when reaching for a title bar. This covers the bar and
 * everything above it, so the whole top band behaves as one handle.
 * Elements below (thread, rail) declare no-drag for themselves.
 *
 * Only the OS sees it: the drag region comes from -webkit-app-region alone,
 * whatever lies on top. To the page it must be transparent - it lies over
 * the bar, and on top it took the clicks meant for the Hide button, whose
 * no-drag hole in the region let them through to it (and showed its grab
 * hand there). Inside the region macOS shows its own arrow, so a cursor set
 * here never showed anyway. */
.companion-window::before {
  content: "";
  position: absolute;
  inset: 0 0 auto 0;
  /* window padding (8) + bar height (34) + a hair, so the region ends ON
     the bar's lower edge rather than short of it. */
  height: 43px;
  -webkit-app-region: drag;
  pointer-events: none;
  z-index: 1;
}

/* Reserve space beside the microphone for the browser-only PiP control. */
.companion-window:has(.pop-out) :deep(.rail.right) { max-width:calc(100% - 80px); }
.pop-out {
  position: absolute;
  bottom: 30px;
  left: 60px;
  z-index: 201;
  padding: 0;
  width: 24px;
  height: 24px;
  font: inherit;
  font-size: 16px;
  letter-spacing: normal;
  text-transform: none;
  color: var(--ink);
  background: var(--panel-solid);
  border: 1px solid var(--muted);
  border-radius: 4px;
  cursor: pointer;
  -webkit-app-region: no-drag;
}
.pop-out:hover {
  color: var(--cyan-hi);
  border-color: var(--cyan);
}
</style>
