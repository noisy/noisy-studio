<script setup lang="ts">
/** "Show widget" in the footer: brings up the desktop widget, like the menu-bar
 * icon's "Show widget" (Krzysztof, 2026-12-11 - in place of the browser-era
 * Float button). Only the desktop shell can do it, so in a browser the slot
 * stays empty; the slot itself stays, so the footer's right edge holds. */
const shell = (window as unknown as { noisyShell?: { showWidget?: () => void } }).noisyShell;
const canShow = typeof shell?.showWidget === "function";
const showWidget = () => shell?.showWidget?.();
</script>

<template>
  <span class="show-widget-slot">
    <button v-if="canShow" type="button" class="show-widget" title="Bring up the floating widget" @click="showWidget">Show widget</button>
  </span>
</template>

<style scoped>
.show-widget-slot { display:flex; align-items:center; }
.show-widget { padding:2px 8px; font:inherit; font-size:11px; letter-spacing:normal; text-transform:none; color:var(--muted); background:transparent; border:1px solid var(--line); border-radius:4px; cursor:pointer; }
.show-widget:hover { color:var(--ink); border-color:var(--line-strong); background:var(--surface-hover); }
.show-widget:focus-visible { outline:2px solid var(--cyan); outline-offset:1px; }
</style>
