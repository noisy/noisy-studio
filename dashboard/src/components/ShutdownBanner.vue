<script setup lang="ts">
/** Graceful-shutdown countdown (#35). Presentational. "restart now" must
 * acknowledge the click at once and keep saying RESTARTING until the daemon
 * goes away: the daemon waits for idle, and a live "restart now" at 0 s
 * reads as a dead button. The parent derives `restarting` from the daemon. */
withDefaults(
  defineProps<{
    pending?: boolean;
    /** Restart requested or accepted, until the daemon leaves. */
    restarting?: boolean;
    label: string; // "4:52" or "19s"
    /** D5: full-width top-of-page bar, three columns - countdown |
     * restart-now | a big amber CANCEL filling the rest. */
    variant?: "card-d5";
  }>(),
  { variant: "card-d5" },
);
defineEmits<{ restartNow: []; cancel: []; postpone: [] }>();

// Fits "RESTARTING..." so the label swap never moves the buttons beside it.
const NOW_BUTTON_PX = 128;
</script>

<template>
  <div class="sb" :class="`v-${variant}`" :style="{ '--now-button': NOW_BUTTON_PX + 'px' }">
    <div class="col-count">
      <span class="msg">
        <b>DAEMON RESTART</b>
        <i>speech is safe — it waits</i>
      </span>
      <span class="count">{{ label }}</span>
    </div>
    <button class="act now restart-now" :class="{ restarting }" :disabled="pending || restarting" @click="$emit('restartNow')">
      {{ restarting ? "RESTARTING" : "restart now" }}<span v-if="restarting" class="dots" aria-hidden="true"><i>.</i><i>.</i><i>.</i></span>
    </button>
    <button class="act now postpone" :disabled="pending || restarting" @click="$emit('postpone')">+1 min</button>
    <button class="act cancel" :disabled="pending || restarting" @click="$emit('cancel')">✕ CANCEL</button>
  </div>
</template>

<style scoped>
.sb { display:flex; flex-wrap:wrap; align-items:center; gap:10px; width:100%; padding:12px 16px; border:1px solid var(--waiting-dim); border-radius:10px; background:color-mix(in srgb, var(--waiting) 10%, var(--bg1)); color:var(--waiting); }
.col-count { display:flex; align-items:center; gap:16px; margin-right:auto; }
.msg { display:flex; flex-direction:column; font-size:12px; }
.msg i { font-size:11px; font-style:normal; color:var(--muted); }
.count { font:600 22px var(--mono); }
.act { padding:9px 14px; background:var(--panel); color:var(--ink); border:1px solid var(--line-strong); font-size:12px; }
.act:hover { border-color:var(--waiting); }
.restart-now { box-sizing:border-box; min-width:var(--now-button); }
.act.cancel { background:var(--waiting); color:var(--bg0); border-color:var(--waiting); }
.dots i { font-style:normal; }
</style>
