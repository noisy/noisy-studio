<script setup lang="ts">
/* A draggable column edge: drag, or focus it and use the arrow keys;
 * double-click restores the default. Pure input: the parent owns the
 * width and places the handle on its edge (CSS `left`). `grows` says which
 * way the column widens - the conversation list grows right, the rail on
 * the other side of the log grows left. */
import type { ColumnWidthSpec } from "../composables/useColumnWidth";

const props = withDefaults(defineProps<{ width: number; limits: ColumnWidthSpec; label: string; grows?: "right" | "left" }>(), { grows: "right" });
const emit = defineEmits<{ resize: [px: number]; reset: [] }>();

const direction = () => (props.grows === "left" ? -1 : 1);

function startDrag(event: PointerEvent) {
  const handle = event.currentTarget as HTMLElement;
  const startX = event.clientX;
  const startWidth = props.width;
  handle.setPointerCapture(event.pointerId);
  const move = (e: PointerEvent) => emit("resize", startWidth + direction() * (e.clientX - startX));
  const stop = () => {
    handle.removeEventListener("pointermove", move);
    handle.removeEventListener("pointerup", stop);
    document.body.classList.remove("resizing-column");
  };
  handle.addEventListener("pointermove", move);
  handle.addEventListener("pointerup", stop);
  document.body.classList.add("resizing-column");
}

function onKey(event: KeyboardEvent) {
  const toward = event.key === "ArrowLeft" ? -1 : event.key === "ArrowRight" ? 1 : 0;
  if (!toward) return;
  event.preventDefault();
  emit("resize", props.width + direction() * toward * props.limits.step);
}
</script>

<template>
  <div
    class="column-resizer"
    role="separator"
    aria-orientation="vertical"
    :aria-label="label"
    :aria-valuenow="width"
    :aria-valuemin="limits.min"
    :aria-valuemax="limits.max"
    tabindex="0"
    title="Drag to resize · double-click to reset"
    @pointerdown.prevent="startDrag"
    @keydown="onKey"
    @dblclick="emit('reset')"
  />
</template>

<style scoped>
/* A wide invisible grab area centred on the edge; a thin line shows on hover. */
.column-resizer { position:absolute; top:0; bottom:0; width:16px; cursor:col-resize; touch-action:none; z-index:2; }
.column-resizer::after { content:""; position:absolute; top:0; bottom:0; left:7px; width:2px; border-radius:1px; background:transparent; transition:background .12s; }
.column-resizer:hover::after, .column-resizer:focus-visible::after { background:var(--line-strong); }
.column-resizer:focus-visible { outline:none; }
</style>
