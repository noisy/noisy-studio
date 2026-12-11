<script setup lang="ts">
/** A theme's palette in four groups. Each chip paints var(--token) inside
 *  the theme's scope, so what you see is what the components get; the value
 *  printed under it is the one the theme computed. */
import { computed } from "vue";
import type { BaseId } from "../theme/bases";
import { presetById } from "../theme/presets";
import { themeTokens } from "../theme/tokens";

const props = defineProps<{ theme: BaseId }>();

const GROUPS = [
  { title: "Surfaces", tokens: [["--bg0", "page"], ["--panel", "panel"], ["--surface-hover", "selected"], ["--line-strong", "line"]] },
  { title: "Text", tokens: [["--ink", "ink"], ["--muted", "muted"], ["--cyan", "chrome"]] },
  { title: "Taste", tokens: [["--brand-accent", "you"], ["--agent-accent", "agent"], ["--accent-surface", "your bubble"], ["--agent-surface", "its bubble"]] },
  { title: "Meaning", tokens: [["--waiting", "waiting"], ["--red", "mute"], ["--green", "speaking"], ["--violet", "thinking"]] },
] as const;

const values = computed(() => themeTokens(presetById(props.theme)!.values).vars);
</script>

<template>
  <div class="palette">
    <div v-for="g in GROUPS" :key="g.title" class="group">
      <div class="gtitle">{{ g.title }}</div>
      <div class="chips">
        <div v-for="[token, label] in g.tokens" :key="token" class="chip" :title="`${token} ${values[token]}`">
          <span class="sw" :style="{ background: `var(${token})` }" />
          <span class="name">{{ label }}</span>
          <span class="hex">{{ values[token] }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.palette { display:flex; flex-wrap:wrap; gap:10px 18px; }
.gtitle { margin-bottom:4px; font:600 10px/1 var(--sans); letter-spacing:.06em; text-transform:uppercase; color:var(--muted); }
.chips { display:flex; gap:6px; }
.chip { display:grid; justify-items:start; gap:2px; width:62px; }
.sw { width:100%; height:22px; border-radius:5px; box-shadow:inset 0 0 0 1px color-mix(in srgb, var(--ink) 18%, transparent); }
.name { font:11px/1.2 var(--sans); color:var(--ink); white-space:nowrap; }
.hex { font:10px/1.2 var(--mono); color:var(--muted); }
</style>
