<script setup lang="ts">
/* The conversation's rail, right of the log: everything about THIS
 * conversation - voice, real-time, tasks, settings, and the turn history
 * pinned to the bottom (the parent fills the slot in that order). Its width
 * is the user's: drag its left edge, or focus the edge and use the arrows
 * (180-460 px, remembered per browser). The log keeps LOG_MIN_PX: in a
 * narrow window the rail gives way first. Each block inside lays itself out
 * by its own width. */
import { computed, onBeforeUnmount, onMounted, ref } from "vue";
import ColumnResizer from "./ColumnResizer.vue";
import { RAIL_WIDTH, useColumnWidth } from "../composables/useColumnWidth";

const LOG_MIN_PX = 384; // about 360 px of log beside the gap

const rail = useColumnWidth(RAIL_WIDTH);
const geometry = computed(() => ({ "--rail-width": `${rail.width.value}px`, "--rail-min": `${RAIL_WIDTH.min}px`, "--log-min": `${LOG_MIN_PX}px` }));

// The drawn width can be less than the chosen one (the log's minimum), so
// a drag or an arrow key starts from what is on screen.
const shell = ref<HTMLElement | null>(null);
const drawn = ref(rail.width.value);
let observer: ResizeObserver | undefined;
onMounted(() => {
  if (!shell.value || typeof ResizeObserver === "undefined") return;
  observer = new ResizeObserver(() => { drawn.value = Math.round(shell.value?.getBoundingClientRect().width ?? rail.width.value); });
  observer.observe(shell.value);
});
onBeforeUnmount(() => observer?.disconnect());
</script>

<template>
  <div ref="shell" class="rail-shell" :style="geometry">
    <ColumnResizer class="rail-resizer" :width="drawn" :limits="RAIL_WIDTH" label="Resize the conversation rail" grows="left" @resize="rail.set" @reset="rail.reset" />
    <aside class="convo-rail"><slot /></aside>
  </div>
</template>
