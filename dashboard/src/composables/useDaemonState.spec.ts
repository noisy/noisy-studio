import { mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import type { DaemonState } from "./useDaemonState";
import { resetDaemonState, STATUS_READ_LIMIT_MS, useDaemonState } from "./useDaemonState";
import { SWITCH_TIMEOUT_MS } from "../api/client";

const STATUS = {
  active_agent: "agent-a",
  agents: { "agent-a": 1, "agent-b": 1 },
  queued: 0,
};

function jsonResponse(body: unknown) {
  return { ok: true, json: () => Promise.resolve(body) };
}

function mountComposable(pollMs = 400): { state: DaemonState; unmount: () => void } {
  let state!: DaemonState;
  const Host = defineComponent({
    setup() {
      state = useDaemonState(pollMs);
      return () => h("div");
    },
  });
  const wrapper = mount(Host);
  return { state, unmount: () => wrapper.unmount() };
}

async function flush() {
  // Let the chained awaits inside tick() settle (fetch → json → assignment,
  // three sequential requests deep).
  for (let i = 0; i < 24; i++) await Promise.resolve();
}

/** Stands in for the browser WebSocket: records what was opened and lets a
 * test deliver messages or drop the connection. Never opens on its own, so a
 * test that ignores it exercises the polling fallback. */
class FakeSocket {
  static opened: FakeSocket[] = [];
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeSocket.opened.push(this);
  }
  deliver(message: object) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
  close() {
    if (this.closed) return;
    this.closed = true;
    this.onclose?.();
  }
}

beforeEach(() => {
  vi.useFakeTimers();
  FakeSocket.opened = [];
  vi.stubGlobal("WebSocket", FakeSocket);
});
afterEach(() => {
  resetDaemonState(); // the state is now app-wide; each case starts clean
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("useDaemonState", () => {
  it("polls status, utterances and character for the viewed agent", async () => {
    const fetchMock = vi.fn(async (url: string) => {
      if (url.startsWith("/status")) return jsonResponse(STATUS);
      if (url.startsWith("/utterances"))
        return jsonResponse({ utterances: [{ id: 1, agent: "agent-a" }, { id: 2, agent: "agent-b" }] });
      if (url.startsWith("/events")) return jsonResponse({ events: [] });
      return jsonResponse({ character: { voice: "altair" } });
    });
    vi.stubGlobal("fetch", fetchMock);

    const { state, unmount } = mountComposable();
    await flush();

    expect(state.status.value?.active_agent).toBe("agent-a");
    expect(state.viewedAgent.value).toBe("agent-a"); // follows active until pinned
    expect(state.utterances.value).toEqual([{ id: 1, agent: "agent-a" }]); // viewed slice
    expect(state.allUtterances.value).toHaveLength(2); // full list for badges
    expect(state.character.value?.voice).toBe("altair");
    expect(state.offline.value).toBe(false);
    unmount();
  });

  it.each([true, false])("shows the daemon storage failure once (local first %s)", async (localFirst) => {
    const event = { seq: 1, ts: Date.now() / 1000, kind: "settings_error", detail: "Check storage" };
    vi.stubGlobal("fetch", async (url: string) => {
      if (url.startsWith("/status")) return jsonResponse(STATUS);
      if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
      if (url.startsWith("/events")) return jsonResponse({ events: [event] });
      return jsonResponse({ character: {} });
    });
    const { state, unmount } = mountComposable();
    if (localFirst) state.reportError("settings_error", "Could not save");
    await flush();
    if (!localFirst) state.reportError("settings_error", "Could not save");
    expect(state.errors.value).toEqual([event]);
    unmount();
  });

  it.each([
    { kind: "settings_error", local: 0, remote: 2, age: 0, expected: [1, 2] },
    { kind: "settings_error", local: 1, remote: 1, age: 2, expected: [0, 1] },
    { kind: "stt_error", local: 1, remote: 1, age: 0, expected: [0, 1] },
    { kind: "settings_error", local: 2, remote: 2, age: 0, expected: [1, 2] },
    { kind: "settings_error", local: 1, remote: 2, age: 0, expected: [1, 2] },
  ])("pairs $kind once per failure ($local local, $remote remote, $age s apart)", async ({ kind, local, remote, age, expected }) => {
    const ts = Date.now() / 1000 - age;
    const events = Array.from({ length: remote }, (_, i) => ({ seq: i + 1, ts, kind, detail: "Failure" }));
    vi.stubGlobal("fetch", async (url: string) => {
      if (url.startsWith("/status")) return jsonResponse(STATUS);
      if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
      if (url.startsWith("/events")) return jsonResponse({ events });
      return jsonResponse({ character: {} });
    });
    const { state, unmount } = mountComposable();
    for (let i = 0; i < local; i++) state.reportError(kind, "Failure");
    await flush();
    expect(state.errors.value.map(e => e.seq)).toEqual(expected);
    unmount();
  });

  it("does not reuse a streamed warning for a second local failure", async () => {
    const event = { seq: 1, ts: Date.now() / 1000, kind: "settings_error", detail: "Storage" };
    vi.stubGlobal("fetch", async () => jsonResponse({ ...STATUS, utterances: [], events: [event], character: {} }));
    const { state, unmount } = mountComposable();
    await flush();
    state.reportError("settings_error", "First");
    state.reportError("settings_error", "Second");
    expect(state.errors.value.map(e => e.detail)).toEqual(["Storage", "Second"]);
    unmount();
  });

  it("keeps an unrelated local warning beside the daemon's settings failure", async () => {
    const event = { seq: 1, ts: Date.now() / 1000, kind: "settings_error", detail: "Storage" };
    vi.stubGlobal("fetch", async () => jsonResponse({ ...STATUS, utterances: [], events: [event], character: {} }));
    const { state, unmount } = mountComposable();
    state.reportError("character_save_error", "Character");
    await flush();
    expect(state.errors.value.map(e => e.kind)).toEqual(["character_save_error", "settings_error"]);
    unmount();
  });

  it("does not reuse a daemon warning that replaced a local one for the next local failure", async () => {
    const event = { seq: 1, ts: Date.now() / 1000, kind: "settings_error", detail: "Storage" };
    vi.stubGlobal("fetch", async () => jsonResponse({ ...STATUS, utterances: [], events: [event], character: {} }));
    const { state, unmount } = mountComposable();
    state.reportError("settings_error", "First");
    await flush();
    state.reportError("settings_error", "Second");
    expect(state.errors.value.map(e => e.detail)).toEqual(["Storage", "Second"]);
    unmount();
  });

  it("collects only error events from the daemon's event stream", async () => {
    let served = false;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.startsWith("/status")) return jsonResponse(STATUS);
        if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
        if (url.startsWith("/events")) {
          if (served) return jsonResponse({ events: [] });
          served = true;
          return jsonResponse({
            events: [
              { seq: 1, ts: 1, kind: "transcript", detail: "hello" },
              { seq: 2, ts: 2, kind: "stt_error", detail: "HTTP 500" },
            ],
          });
        }
        return jsonResponse({ character: {} });
      }),
    );

    const { state, unmount } = mountComposable();
    await flush();

    expect(state.errors.value).toEqual([
      { seq: 2, ts: 2, kind: "stt_error", detail: "HTTP 500" },
    ]);
    unmount();
  });

  it("counts every failure once, past the size of the kept list", async () => {
    const event = { seq: 1, ts: Date.now() / 1000, kind: "settings_error", detail: "Storage" };
    vi.stubGlobal("fetch", async () => jsonResponse({ ...STATUS, utterances: [], events: [event], character: {} }));
    const { state, unmount } = mountComposable();
    state.reportError("settings_error", "The same failure, seen here first");
    await flush();
    for (let i = 0; i < 30; i++) state.reportError("command_error", "Replay · Voice service offline.");

    expect([state.errors.value.length, state.errorCount.value]).toEqual([20, 31]);
    unmount();
  });

  it.each([
    { kind: "command_error", offline: false, sent: [{ kind: "command_error", detail: "Replay · No confirmation" }] },
    { kind: "settings_error", offline: false, sent: [] }, // the daemon recorded it itself
    { kind: "command_error", offline: true, sent: [] },
  ])("leaves $kind in the daemon's trail (offline $offline)", async ({ kind, offline, sent }) => {
    const reports: unknown[] = [];
    vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
      if (url === "/warnings") reports.push(JSON.parse(String(init?.body)));
      if (offline) throw new TypeError("fetch failed");
      return jsonResponse({ ...STATUS, utterances: [], events: [], character: {} });
    });
    const { state, unmount } = mountComposable();
    await flush();

    state.reportError(kind, "Replay · No confirmation");

    expect(reports).toEqual(sent);
    unmount();
  });

  it("sends a status change the chat machine cannot explain to the trail, and shows nothing", async () => {
    const card = { id: 7, role: "user", agent: "agent-a", started_at: 100 };
    let poll = 0;
    const reports: unknown[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url === "/warnings") reports.push(JSON.parse(String(init?.body)));
        if (url.startsWith("/status")) return jsonResponse(STATUS);
        if (url.startsWith("/utterances")) {
          poll += 1;
          // Legal hop first, then a resurrection no event chain explains.
          const status = poll === 1 ? "recording…" : poll === 2 ? "delivered to Claude" : "recording…";
          return jsonResponse({ utterances: [{ ...card, status }] });
        }
        if (url.startsWith("/events")) return jsonResponse({ events: [] });
        return jsonResponse({ character: {} });
      }),
    );
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});

    const { state, unmount } = mountComposable();
    await flush();
    await vi.advanceTimersByTimeAsync(400); // recording → delivered: legal path
    await flush();
    expect(reports).toEqual([]);

    await vi.advanceTimersByTimeAsync(400); // delivered → recording: resurrection
    await flush();
    expect([reports, state.errorCount.value]).toEqual([
      [{ kind: "machine_violation", detail: '#7 user: "delivered to Claude" → "recording…"' }], 0]);
    expect(warn).toHaveBeenCalledOnce();
    warn.mockRestore();
    unmount();
  });

  it("leaves dictated words out: they are pasted into an app, not delivered", async () => {
    const card = { id: 8, role: "user", agent: "", started_at: 100, dictation: 1 };
    const steps = ["transcribing…", "dictation — inserting…", "dictation — inserted into Notes"];
    let poll = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string) => {
      if (url.startsWith("/status")) return jsonResponse(STATUS);
      if (url.startsWith("/utterances")) return jsonResponse({ utterances: [{ ...card, status: steps[Math.min(poll++, 2)] }] });
      if (url.startsWith("/events")) return jsonResponse({ events: [] });
      return jsonResponse({ character: {} });
    }));
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});

    const { unmount } = mountComposable();
    await flush();
    await vi.advanceTimersByTimeAsync(800);
    await flush();

    expect([poll > 2, warn.mock.calls]).toEqual([true, []]);
    warn.mockRestore();
    unmount();
  });

  it("flips offline when the daemon is unreachable and back when it answers", async () => {
    let failing = true;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (failing) throw new TypeError("fetch failed");
        if (url.startsWith("/status")) return jsonResponse(STATUS);
        if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
        if (url.startsWith("/events")) return jsonResponse({ events: [] });
        return jsonResponse({ character: {} });
      }),
    );

    const { state, unmount } = mountComposable();
    await flush();
    expect(state.offline.value).toBe(true);

    failing = false;
    await vi.advanceTimersByTimeAsync(400);
    await flush();
    expect(state.offline.value).toBe(false);
    unmount();
  });

  it("selectAgent posts the switch and then follows the daemon's answer", async () => {
    let active = "agent-a";
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/status")) return jsonResponse({ ...STATUS, active_agent: active });
      if (url.startsWith("/active-agent")) {
        active = JSON.parse(String(init?.body)).name;
        return jsonResponse({ active_agent: active });
      }
      if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
      if (url.startsWith("/events")) return jsonResponse({ events: [] });
      return jsonResponse({ character: {} });
    });
    vi.stubGlobal("fetch", fetchMock);

    const { state, unmount } = mountComposable();
    await flush();
    state.selectAgent("agent-b");

    expect(state.viewedAgent.value).toBe("agent-b"); // optimistic preview
    expect(fetchMock).toHaveBeenCalledWith("/active-agent", expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ name: "agent-b" }),
    }));
    await flush();
    await vi.advanceTimersByTimeAsync(400);
    await flush();
    expect(state.viewedAgent.value).toBe("agent-b"); // the daemon agreed
    unmount();
  });

  /* #65: the dashboard and the desktop companion are separate Electron
   * windows, so separate copies of this module. The only state they share is
   * the daemon's active_agent - a selection made in the OTHER window arrives
   * here as a status change and must win over anything chosen locally. */
  it("follows a switch made elsewhere, even after a local selection", async () => {
    let active = "agent-a";
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.startsWith("/status")) return jsonResponse({ ...STATUS, active_agent: active });
        if (url.startsWith("/active-agent")) {
          active = JSON.parse(String(init?.body)).name;
          return jsonResponse({ active_agent: active });
        }
        if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
        if (url.startsWith("/events")) return jsonResponse({ events: [] });
        return jsonResponse({ character: {} });
      }),
    );

    const { state, unmount } = mountComposable();
    await flush();
    state.selectAgent("agent-b");
    await flush();
    expect(state.viewedAgent.value).toBe("agent-b");

    active = "agent-a"; // the other window clicked its tab
    await vi.advanceTimersByTimeAsync(400);
    await flush();
    expect(state.viewedAgent.value).toBe("agent-a");
    unmount();
  });

  it("gives up on a switch the daemon never answers, and sends the next click", async () => {
    let active = "agent-a";
    const asked: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string, init?: RequestInit) => {
        if (url.startsWith("/status")) return Promise.resolve(jsonResponse({ ...STATUS, active_agent: active }));
        if (url.startsWith("/active-agent")) {
          const name = JSON.parse(String(init?.body)).name;
          asked.push(name);
          if (name === "agent-b") {
            return new Promise((_, reject) => init?.signal?.addEventListener("abort", () => reject(init.signal?.reason)));
          }
          active = name;
          return Promise.resolve(jsonResponse({ active_agent: active }));
        }
        if (url.startsWith("/utterances")) return Promise.resolve(jsonResponse({ utterances: [] }));
        if (url.startsWith("/events")) return Promise.resolve(jsonResponse({ events: [] }));
        return Promise.resolve(jsonResponse({ character: {} }));
      }),
    );

    const { state, unmount } = mountComposable();
    await flush();
    state.selectAgent("agent-b"); // the daemon never answers this one
    state.selectAgent("agent-c");
    await flush();
    expect(asked).toEqual(["agent-b"]);

    await vi.advanceTimersByTimeAsync(SWITCH_TIMEOUT_MS);
    await flush();
    expect(asked).toEqual(["agent-b", "agent-c"]);
    expect(state.viewedAgent.value).toBe("agent-c");
    unmount();
  });

  it("shows who the daemon actually gave the mic to when it refuses a click", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        if (url.startsWith("/status")) return jsonResponse({ ...STATUS, active_agent: "agent-a" });
        if (url.startsWith("/active-agent")) return jsonResponse({ active_agent: "agent-a" });
        if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
        if (url.startsWith("/events")) return jsonResponse({ events: [] });
        return jsonResponse({ character: {} });
      }),
    );

    const { state, unmount } = mountComposable();
    await flush();
    state.selectAgent("agent-gone");
    expect(state.viewedAgent.value).toBe("agent-gone");
    await flush();
    expect(state.viewedAgent.value).toBe("agent-a");
    unmount();
  });
});

describe("useDaemonState over the state stream", () => {
  const snapshot = {
    type: "snapshot", v: 2, seq: 1, status: STATUS,
    utterances: [{ id: 1, agent: "agent-a" }],
    events: [{ seq: 4, ts: 1, kind: "stt_error", detail: "old failure" }],
  };

  function countingFetch() {
    return vi.fn(async (url: string) => {
      if (url.startsWith("/status")) return jsonResponse({ ...STATUS, active_agent: "agent-b" });
      if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
      if (url.startsWith("/events")) return jsonResponse({ events: [] });
      return jsonResponse({ character: {} });
    });
  }
  const stateFetches = (fetchMock: ReturnType<typeof countingFetch>) =>
    fetchMock.mock.calls.filter(([url]) => /^\/(status|utterances|events)/.test(url)).length;

  it("renders the pushed state and stops polling while the stream is live", async () => {
    const fetchMock = countingFetch();
    vi.stubGlobal("fetch", fetchMock);
    const { state, unmount } = mountComposable();
    await flush();
    const socket = FakeSocket.opened[0];
    socket.deliver(snapshot);
    socket.deliver({
      type: "patch", v: 2, seq: 2,
      status: [[["queued"], 3]],
      utterances: { remove: [], upsert: [{ id: 2, agent: "agent-a" }] },
      events: [{ seq: 5, ts: 2, kind: "tts_error", detail: "new failure" }],
    });
    const fetchesWhileLive = stateFetches(fetchMock);
    await vi.advanceTimersByTimeAsync(4000);
    await flush();

    expect({
      url: socket.url,
      queued: state.status.value?.queued,
      viewed: state.utterances.value.map((u) => u.id),
      errors: state.errors.value.map((e) => e.detail),
      extraFetches: stateFetches(fetchMock) - fetchesWhileLive,
    }).toEqual({
      url: "ws://localhost:3000/state?v=2",
      queued: 3,
      viewed: [1, 2],
      errors: ["old failure", "new failure"],
      extraFetches: 0,
    });
    unmount();
  });

  it("falls back to polling at once when the stream drops, then reconnects", async () => {
    const fetchMock = countingFetch();
    vi.stubGlobal("fetch", fetchMock);
    const { state, unmount } = mountComposable();
    await flush();
    FakeSocket.opened[0].deliver(snapshot);
    FakeSocket.opened[0].close();
    await flush();
    const polledActive = state.status.value?.active_agent;
    await vi.advanceTimersByTimeAsync(500);
    FakeSocket.opened[1].deliver({ ...snapshot, seq: 9 });
    await flush();

    expect([polledActive, FakeSocket.opened.length, state.status.value?.active_agent])
      .toEqual(["agent-b", 2, "agent-a"]);
    unmount();
  });

  it("drops a stream that skipped a patch and takes a fresh snapshot", async () => {
    vi.stubGlobal("fetch", countingFetch());
    const { unmount } = mountComposable();
    await flush();
    const first = FakeSocket.opened[0];
    first.deliver(snapshot);
    first.deliver({ type: "patch", v: 2, seq: 5, status: [[["queued"], 1]] });
    await vi.advanceTimersByTimeAsync(500);

    expect([first.closed, FakeSocket.opened.length]).toEqual([true, 2]);
    unmount();
  });

  it("keeps pulling events beside a v1 stream that does not carry them", async () => {
    const fetchMock = countingFetch();
    vi.stubGlobal("fetch", fetchMock);
    const { unmount } = mountComposable();
    await flush();
    FakeSocket.opened[0].deliver({ type: "snapshot", status: STATUS, utterances: [] });
    fetchMock.mockClear();
    await vi.advanceTimersByTimeAsync(800);
    await flush();

    const urls = fetchMock.mock.calls.map(([url]) => url.split("?")[0]);
    expect(urls).toEqual(["/events", "/events"]);
    unmount();
  });

  it("closes the stream with the last subscriber", async () => {
    vi.stubGlobal("fetch", countingFetch());
    const { unmount } = mountComposable();
    await flush();
    unmount();
    await vi.advanceTimersByTimeAsync(5000);

    expect([FakeSocket.opened.length, FakeSocket.opened[0].closed]).toEqual([1, true]);
  });
});

describe("voice recipient synchronization", () => {
  function daemon(switchAgent: (name: string) => Promise<string>, readStatus = async () => STATUS) {
    vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
      if (url === "/status") return jsonResponse(await readStatus());
      if (url === "/active-agent") {
        const name = JSON.parse(String(init?.body)).name;
        return jsonResponse({ active_agent: await switchAgent(name) });
      }
      if (url.startsWith("/utterances")) return jsonResponse({ utterances: [] });
      if (url.startsWith("/events")) return jsonResponse({ events: [] });
      return jsonResponse({ character: {} });
    });
    return mountComposable();
  }

  it.each(["agent-a", "agent-b"])("reconciles a lost reply with %s even on a quiet stream", async (active) => {
    let current = STATUS;
    const { state, unmount } = daemon(async () => {
      current = { ...STATUS, active_agent: active };
      throw new Error("lost reply");
    }, async () => current);
    await flush();
    FakeSocket.opened[0].deliver({ type: "snapshot", v: 2, seq: 1, status: STATUS, utterances: [] });
    state.selectAgent("agent-b");
    await flush();

    expect([state.viewedAgent.value, state.utterancesFor.value, state.status.value?.active_agent,
      state.errors.value.at(-1)?.kind]).toEqual([active, active, active, "tab_switch_failed"]);
    unmount();
  });

  it("keeps a switch pending until the replica confirms the recipient", async () => {
    const { state, unmount } = daemon(async name => name);
    await flush();
    state.selectAgent("agent-b");
    await flush();
    expect(state.viewedAgent.value).toBe("agent-b");
    expect(state.status.value?.active_agent).toBe("agent-a");
    expect(state.intents.labels.value).toEqual(["Switch conversation"]);
    await vi.advanceTimersByTimeAsync(5500);
    expect(state.viewedAgent.value).toBe("agent-a");
    expect(state.errors.value.at(-1)?.kind).toBe("tab_switch_failed");
    unmount();
  });

  it("serializes clicks and skips superseded requests", async () => {
    let finish!: () => void;
    const send = vi.fn((name: string) => new Promise<string>(resolve => { finish = () => resolve(name); }));
    const { state, unmount } = daemon(send);
    await flush();
    state.selectAgent("agent-b");
    state.selectAgent("agent-c");
    state.selectAgent("agent-a");
    expect(send.mock.calls).toEqual([["agent-b"]]);
    finish();
    await flush();
    expect([send.mock.calls, state.viewedAgent.value]).toEqual([[["agent-b"], ["agent-a"]], "agent-a"]);
    finish();
    await flush();
    expect(state.viewedAgent.value).toBe("agent-a");
    unmount();
  });

  it("keeps a switch made in another window while the local reply is in flight", async () => {
    let finish!: () => void;
    const { state, unmount } = daemon(name => new Promise(resolve => { finish = () => resolve(name); }));
    await flush();
    const socket = FakeSocket.opened[0];
    socket.deliver({ type: "snapshot", v: 2, seq: 1, status: STATUS, utterances: [] });
    state.selectAgent("agent-b");
    socket.deliver({ type: "patch", v: 2, seq: 2, status: [[["active_agent"], "agent-b"]] });
    socket.deliver({ type: "patch", v: 2, seq: 3, status: [[["active_agent"], "agent-a"]] });
    finish();
    await flush();

    expect([state.viewedAgent.value, state.utterancesFor.value]).toEqual(["agent-a", "agent-a"]);
    unmount();
  });

  it("ignores an earlier poll after a newer one has applied", async () => {
    let finish!: (value: typeof STATUS) => void;
    const read = vi.fn(async () => ({ ...STATUS, active_agent: "agent-b" }))
      .mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
    const { state, unmount } = daemon(async name => name, read);
    await vi.advanceTimersByTimeAsync(400);
    finish(STATUS);
    await flush();

    expect([state.viewedAgent.value, state.status.value?.active_agent]).toEqual(["agent-b", "agent-b"]);
    unmount();
  });
});

it("probes a silent stream, keeps stale state, refuses close and replays only the last order", async () => {
  let failing = false;
  const posts: string[] = [];
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "POST") posts.push(url + init.body);
    if (failing) throw new Error("offline");
    return jsonResponse({ ...STATUS, utterances: [], events: [], character: {} });
  });
  vi.stubGlobal("fetch", fetchMock);
  const { state, unmount } = mountComposable();
  await flush();
  FakeSocket.opened[0].deliver({ type: "snapshot", v: 2, seq: 1, status: STATUS, utterances: [] });
  failing = true;
  await vi.advanceTimersByTimeAsync(10000);
  expect(state.offline.value).toBe(true);
  FakeSocket.opened[0].deliver({ type: "patch", v: 2, seq: 2, status: [[["active_agent"], "agent-b"]] });
  expect(state.offline.value).toBe(true);
  state.dismissAgent("agent-a");
  expect(state.errors.value.at(-1)?.detail).toContain("offline");
  expect(state.viewedAgent.value).toBe("agent-a");
  state.reorderAgents(["agent-a", "agent-b"]);
  state.reorderAgents(["agent-b", "agent-a"]);
  expect(posts).toEqual([]);
  failing = false;
  await vi.advanceTimersByTimeAsync(400);
  expect(posts).toEqual(['/reorder-agents{"order":["agent-b","agent-a"]}']);
  unmount();
});

const FIRST_READ_MS = 20000; // let the first (polled) read land before the stream opens
const QUIET_MS = 6000; // the stream's silence before a probe read
function slowStatus(answerMs: number) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    if (url.startsWith("/status")) await new Promise(resolve => setTimeout(resolve, answerMs));
    return jsonResponse({ ...STATUS, utterances: [], events: [], character: {} });
  }));
}
async function liveStream() {
  const daemon = mountComposable();
  await vi.advanceTimersByTimeAsync(FIRST_READ_MS);
  FakeSocket.opened[0].deliver({ type: "snapshot", v: 2, seq: 1, status: STATUS, utterances: [] });
  return daemon;
}

it("keeps a live stream through a status read slower than the old 3 s limit", async () => {
  slowStatus(5000);
  const { state, unmount } = await liveStream();
  await vi.advanceTimersByTimeAsync(QUIET_MS + 5500);

  expect([state.offline.value, FakeSocket.opened.length, FakeSocket.opened[0].closed]).toEqual([false, 1, false]);
  unmount();
});

it("goes offline after the status limit, and counts a late answer as contact", async () => {
  slowStatus(STATUS_READ_LIMIT_MS + 2000);
  const { state, unmount } = await liveStream();
  await vi.advanceTimersByTimeAsync(QUIET_MS + STATUS_READ_LIMIT_MS + 100);
  const atLimit = [state.offline.value, FakeSocket.opened[0].closed];
  await vi.advanceTimersByTimeAsync(2000); // the probe's own answer, late

  expect([...atLimit, state.offline.value]).toEqual([true, true, false]);
  unmount();
});
