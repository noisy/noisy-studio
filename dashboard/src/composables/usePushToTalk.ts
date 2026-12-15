import { onMounted, onUnmounted, type Ref } from "vue";
import { setPtt } from "../api/client";
import type { Intents } from "./useIntents";
import type { DaemonStatus } from "../types";

const RENEW_MS = 500;

export function usePushToTalk(status: Ref<DaemonStatus | null>, taskReviewOpen: Ref<boolean>, intents: Pick<Intents, "run">) {
  // A failed renewal ends this physical hold. Never restart recording on
  // reconnect, and never let a late response cancel the next press.
  let pttTimer: ReturnType<typeof setInterval> | undefined;
  let generation = 0;
  function startPtt() {
    if (pttTimer) return;
    const hold = ++generation;
    let renewing = false;
    let renewals = 0;
    async function renew() {
      if (renewing) return;
      renewing = true;
      // Only the press shows as pending; a renewal every RENEW_MS would flash.
      const ok = await intents.run({
        key: `ptt:${hold}`, label: "Push to talk", policy: "refuse", quiet: renewals++ > 0,
        send: () => setPtt(true),
      });
      renewing = false;
      if (!ok && generation === hold) {
        clearInterval(pttTimer);
        pttTimer = undefined;
      }
    }
    pttTimer = setInterval(renew, RENEW_MS);
    void renew();
  }
  function stopPtt() {
    if (!pttTimer) return;
    clearInterval(pttTimer);
    pttTimer = undefined;
    void intents.run({
      key: `release:${generation}`, label: "Release microphone", policy: "refuse",
      send: () => setPtt(false),
    });
  }

  // Space = the talk button, but never while typing into a field.
  function isTypingTarget(target: EventTarget | null): boolean {
    return target instanceof HTMLElement && (target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName));
  }
  function onKeyDown(event: KeyboardEvent) {
    if (taskReviewOpen.value || event.code !== "Space" || isTypingTarget(event.target)) return;
    if (status.value?.detection_mode !== "ptt" || status.value?.muted) return;
    event.preventDefault(); // don't scroll / re-click focused buttons
    if (!event.repeat) startPtt();
  }
  function onKeyUp(event: KeyboardEvent) {
    if (event.code !== "Space") return;
    stopPtt();
  }
  function releaseHiddenPtt() { if (document.hidden) stopPtt(); }
  onMounted(() => {
    addEventListener("blur", stopPtt);
    document.addEventListener("visibilitychange", releaseHiddenPtt);
    addEventListener("keydown", onKeyDown);
    addEventListener("keyup", onKeyUp);
  });
  onUnmounted(() => {
    stopPtt();
    removeEventListener("blur", stopPtt);
    document.removeEventListener("visibilitychange", releaseHiddenPtt);
    removeEventListener("keydown", onKeyDown);
    removeEventListener("keyup", onKeyUp);
  });

  return { startPtt, stopPtt };
}
