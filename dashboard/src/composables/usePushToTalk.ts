import { onMounted, onUnmounted, type Ref } from "vue";
import { setPtt } from "../api/client";
import type { DaemonStatus } from "../types";

const RENEW_MS = 500;

export function usePushToTalk(status: Ref<DaemonStatus | null>, taskReviewOpen: Ref<boolean>) {
  const swallow = () => {}; // A lost renewal expires on the daemon.
  // Push-to-talk: while the button (or the space bar) is physically held we
  // renew the daemon's hold lease (it expires by itself if we die mid-hold).
  let pttTimer: ReturnType<typeof setInterval> | undefined;
  function startPtt() {
    if (pttTimer) return; // already holding (e.g. key auto-repeat)
    setPtt(true).catch(swallow);
    pttTimer = setInterval(() => setPtt(true).catch(swallow), RENEW_MS);
  }
  function stopPtt() {
    if (!pttTimer) return;
    clearInterval(pttTimer);
    pttTimer = undefined;
    setPtt(false).catch(swallow);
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
