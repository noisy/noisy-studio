<script setup lang="ts">
/** A theme on a part of the page: a preview card, a Storybook frame. It
 *  sets every token on its own element (the app sets them on <html>), so
 *  whatever renders inside wears that theme whatever the page wears. Teleported
 *  content leaves the scope and wears the page's theme. */
import { computed } from "vue";
import type { BaseId } from "../theme/bases";
import { presetById } from "../theme/presets";
import { themeStyle } from "../theme/tokens";
import type { ThemeValues } from "../theme/types";

const props = defineProps<{ theme: BaseId | ThemeValues }>();
const style = computed(() => themeStyle(typeof props.theme === "string" ? presetById(props.theme)!.values : props.theme));
</script>

<template>
  <div class="theme-scope" :style="style" :data-theme-tone="style.colorScheme"><slot /></div>
</template>
