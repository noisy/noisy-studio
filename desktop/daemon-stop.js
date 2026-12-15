/* Taking the engine this app started down with it, before the app goes.
 *
 * On SIGTERM the engine saves the conversation and exits within 2 s. Until
 * then it still answers on its port, so an app relaunched in that window
 * attached to a daemon about to vanish, and nothing brought one back. Quit
 * therefore waits for the engine's exit. One that has not gone in time is
 * killed: a main thread stuck in an audio call never even sees the signal. */

const STOP_GRACE_MS = 3000;
// After SIGKILL the exit event follows at once; never wait for it forever.
const KILL_WAIT_MS = 1000;

/** Resolves once `child` has exited, or soon after it had to be killed. */
function stopDaemon(child, { graceMs = STOP_GRACE_MS, killWaitMs = KILL_WAIT_MS } = {}) {
  if (!child || child.exitCode !== null || child.signalCode !== null) return Promise.resolve();
  return new Promise((resolve) => {
    let giveUp = null;
    const kill = setTimeout(() => {
      child.kill("SIGKILL");
      giveUp = setTimeout(resolve, killWaitMs);
    }, graceMs);
    child.once("exit", () => {
      clearTimeout(kill);
      clearTimeout(giveUp);
      resolve();
    });
    child.kill("SIGTERM");
  });
}

/** A before-quit listener: hold the quit until `prepare` settles, then quit. */
function holdQuitUntil(prepare, quit) {
  let stage = "running";
  return (event) => {
    if (stage === "ready") return;
    event.preventDefault();
    if (stage === "preparing") return;
    stage = "preparing";
    new Promise((resolve) => resolve(prepare())) // a throw becomes a rejection
      .catch(() => {})
      .then(() => {
        stage = "ready";
        quit();
      });
  };
}

module.exports = { stopDaemon, holdQuitUntil, STOP_GRACE_MS, KILL_WAIT_MS };
