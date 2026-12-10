import { onBeforeUnmount, readonly, ref } from "vue";

/** The current time in epoch seconds, ticking coarsely - enough for "5 min
 * ago". One timer however many components read it; it stops with the last. */
const TICK_MS = 15_000;
const now = ref(Date.now() / 1000);
let readers = 0;
let timer: ReturnType<typeof setInterval> | undefined;

export function useNow() {
  if (readers++ === 0) {
    now.value = Date.now() / 1000;
    timer = setInterval(() => { now.value = Date.now() / 1000; }, TICK_MS);
  }
  onBeforeUnmount(() => {
    if (--readers === 0) { clearInterval(timer); timer = undefined; }
  });
  return readonly(now);
}
