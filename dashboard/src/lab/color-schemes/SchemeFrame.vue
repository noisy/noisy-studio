<script setup lang="ts">
/** The scheme's wrapper: [data-scheme] scopes its tokens (schemes.css) to
 *  everything inside, as [data-accent] does in tokens.css. It paints itself -
 *  .hud has no background and the page's body keeps the global tokens. */
import "./schemes.css";
import type { SchemeId } from "./schemes";

defineProps<{ scheme: SchemeId }>();
</script>

<template>
  <div class="scheme-frame" :data-scheme="scheme"><slot /></div>
</template>

<style scoped>
.scheme-frame { background:var(--bg0); color:var(--ink); font:14px/1.5 var(--sans); }
</style>
