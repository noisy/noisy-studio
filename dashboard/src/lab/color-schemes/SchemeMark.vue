<script setup lang="ts">
/** The app's mark, recoloured: the exact geometry of desktop/build/icon.svg
 *  (a rounded tile, four rounded bars) with a scheme's colours. A gradient
 *  tile runs top-left to bottom-right. Shipping one means editing the two
 *  fills in icon.svg / icon-dev.svg and running desktop/scripts/build-icons.cjs. */
import { useId } from "vue";
import type { MarkColors } from "./schemes";

withDefaults(defineProps<{ colors: MarkColors; size?: number }>(), { size: 46 });
const gradient = `mark-${useId()}`;
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 46 46" aria-hidden="true">
    <defs v-if="colors.tileTo">
      <linearGradient :id="gradient" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" :stop-color="colors.tile" />
        <stop offset="1" :stop-color="colors.tileTo" />
      </linearGradient>
    </defs>
    <rect x="3" y="3" width="40" height="40" rx="11" :fill="colors.tileTo ? `url(#${gradient})` : colors.tile" />
    <g :stroke="colors.bars" stroke-width="3.2" stroke-linecap="round">
      <path d="M14 17v12 M20 11v24 M26 15v16 M32 19v8" />
    </g>
  </svg>
</template>
