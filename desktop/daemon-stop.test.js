const test = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const { spawn } = require("node:child_process");
const { stopDaemon, holdQuitUntil, STOP_GRACE_MS, KILL_WAIT_MS } = require("./daemon-stop");

function fakeDaemon() {
  const daemon = new EventEmitter();
  Object.assign(daemon, { exitCode: null, signalCode: null, signals: [] });
  daemon.kill = (signal) => daemon.signals.push(signal);
  return daemon;
}

const settled = (promise) => {
  let done = false;
  promise.then(() => (done = true));
  return () => done;
};

test("a daemon that exits on SIGTERM is waited for and never killed", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const daemon = fakeDaemon();

  const stopped = stopDaemon(daemon);
  daemon.emit("exit", 0, null);
  await stopped;
  t.mock.timers.tick(STOP_GRACE_MS + KILL_WAIT_MS);

  assert.deepEqual(daemon.signals, ["SIGTERM"]);
});

test("a daemon still running after the grace period is killed", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const daemon = fakeDaemon();
  const done = settled(stopDaemon(daemon));

  t.mock.timers.tick(STOP_GRACE_MS - 1);
  await Promise.resolve();
  const beforeGrace = [daemon.signals.slice(), done()];
  t.mock.timers.tick(1);
  daemon.emit("exit", null, "SIGKILL");
  await Promise.resolve();

  assert.deepEqual([beforeGrace, daemon.signals, done()], [[["SIGTERM"], false], ["SIGTERM", "SIGKILL"], true]);
});

test("a killed daemon that never reports its exit cannot hold the quit", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const daemon = fakeDaemon();
  const done = settled(stopDaemon(daemon));

  t.mock.timers.tick(STOP_GRACE_MS);
  t.mock.timers.tick(KILL_WAIT_MS);
  await Promise.resolve();

  assert.equal(done(), true);
});

test("no daemon, or one already gone, is left alone", async () => {
  const gone = Object.assign(fakeDaemon(), { exitCode: 0 });

  await Promise.all([stopDaemon(null), stopDaemon(gone)]);

  assert.deepEqual(gone.signals, []);
});

test("a real process that ignores SIGTERM is killed and reaped", async () => {
  const daemon = spawn(process.execPath, ["-e", "process.on('SIGTERM', () => {}); console.log('ready'); setInterval(() => {}, 1000);"]);
  await new Promise((resolve) => daemon.stdout.once("data", resolve));

  await stopDaemon(daemon, { graceMs: 200 });

  assert.equal(daemon.signalCode, "SIGKILL");
});

test("quit waits for preparation once, then passes through", async () => {
  let finishPreparing;
  const preparing = new Promise((resolve) => (finishPreparing = resolve));
  const calls = { prepare: 0, quit: 0 };
  const beforeQuit = holdQuitUntil(() => (calls.prepare += 1, preparing), () => (calls.quit += 1));
  const quitEvent = () => {
    const event = { prevented: false, preventDefault: () => (event.prevented = true) };
    beforeQuit(event);
    return event.prevented;
  };

  const first = quitEvent();
  const whilePreparing = quitEvent();
  const callsWhilePreparing = { ...calls };
  finishPreparing();
  await preparing;
  await new Promise((resolve) => setImmediate(resolve));
  const afterwards = quitEvent();

  assert.deepEqual(
    { first, whilePreparing, callsWhilePreparing, afterwards, calls },
    { first: true, whilePreparing: true, callsWhilePreparing: { prepare: 1, quit: 0 }, afterwards: false, calls: { prepare: 1, quit: 1 } },
  );
});

test("a failed preparation still quits", async () => {
  let quits = 0;
  const beforeQuit = holdQuitUntil(() => Promise.reject(new Error("flush failed")), () => (quits += 1));

  beforeQuit({ preventDefault() {} });
  await new Promise((resolve) => setImmediate(resolve));

  assert.equal(quits, 1);
});
