**Verdict: later.** Worth doing, but not now: Codex can be woken without hooks today, the job is much smaller than #74 assumed, and Codex's own `/voice` removes the hurry.

# Codex without hooks (#74)

Researched 2026-12-15 against Codex CLI 0.177.4, the current stable release
(2026-12-12). **The approach is read from source, not tested.** "Source" links
go to the 0.177.4 code or its tests. No Codex session was started, only
`--version` and `--help`; slice 0 below does the testing. The owner's own Codex
configuration was not looked at.

**The short version.** A normal `codex` in the terminal is now a client of a
shared local app-server. A second client, our daemon, can connect to the same
server and send `turn/start`: it wakes an idle thread and steers a running one.
Codex also stamps the conversation id on every MCP call. Together these
replace the two things we needed hooks for, and he keeps his TUI.

**Pick it up when** one of these is true:
- the owner wants to talk to terminal Codex and Claude in the same place;
- a plugin user asks for it;
- Codex changes hooks in a way that breaks the current plugin.

## 1. What changed since September

| Date | Version | Change | Why it matters |
|---|---|---|---|
| 2026-09-17 | [0.155.0][r155] | Experimental `/voice` in the TUI | Codex has its own voice mode |
| 2026-09-22 | [0.156.0][r156] | `/voice` on by default, F8 toggles it; `--no-daemon` added | Same, for everyone |
| 2026-09-22 | 0.156.0 ([source][meta]) | MCP calls carry `_meta.sessionId` next to the older `threadId` | Identity without a PreToolUse hook |
| 2026-09-25 | [0.157.0][r157] | The TUI starts and joins a shared background server by default ([#47179][p47179]) | **The TUI is now reachable from outside** |
| 2026-10-15 | [0.163.0][r163] | A follow-up steers Codex immediately, also while it is responding | Real mid-turn voice, no tool call needed |
| 2026-10-29 | [0.166.0][r166] | `codex queue --resume` | Wakes a thread that is not loaded |

**Corrections to the September analysis:**
- "No push into an idle TUI exists" was already out of date.
  [0.149.0][r149] (2026-08-20) shipped `codex queue`, and
  [#39034][p39034] made a loaded idle thread pick up messages written by
  another process.
- #17101 was not closed as "not planned". That was
  [#11415](https://github.com/openai/codex/issues/11415).

**Still true:**
- Async hooks cannot wake Codex: "Finishing a background hook doesn't start a
  new turn" ([hooks docs][hooks]).
- MCP notifications are only logged, never shown to the model ([source][mcplog]).

**The linked issues:**

| Issue | State on 2026-12-15 |
|---|---|
| [#18056](https://github.com/openai/codex/issues/18056) MCP `notifications/message` to the model | Open, last comment 2026-06-21 |
| [#15299](https://github.com/openai/codex/issues/15299) inbound MCP notifications | Open, last comment 2026-11-21. It reports `codex queue --resume` waking the TUI in practice |
| [#17543](https://github.com/openai/codex/issues/17543) inject MCP custom notifications | Open, last comment 2026-11-04 |
| [#17101](https://github.com/openai/codex/issues/17101) session control from the TUI | Closed 2026-05-10 for too few upvotes |

### Codex's own voice mode

- **Terminal:** `/voice` or F8 starts a spoken conversation
  ([docs][commands]). It needs a ChatGPT sign-in ([source][voicesrc]).
- **Desktop:** [ChatGPT Voice][voice] starts Codex tasks, checks on them,
  steers them and switches between them by voice. Talking inside an existing
  Codex task is still rolling out.

For someone who only uses Codex, this covers most of what we offer. What stays
ours: Claude and Codex in one place, chosen voices and characters, our speech
providers, talk keys, and one history. That is worth a small adapter, not a
large one.

### How other tools drive Codex

- **T3 Code** starts its own `codex app-server` process ([source][t3]).
- **The VS Code extension** uses app-server too ([docs][appserver]).
- **The SDKs** start a private process: TypeScript wraps the CLI
  ([README][tssdk]), Python runs `app-server` over stdio ([source][pysdk]).
- **[codex-wake](https://github.com/alexx-ftw/codex-wake)** wakes existing
  chats through the queue and app-server (alpha, Linux, Codex 0.166).
- **OpenBot:** no public source found, so nothing is claimed here.

## 2. Options compared

Effort: S = one module and its tests, M = several modules, L = a new product
surface.

| Option | Wakes idle Codex | Mid-turn voice | Typed message waiting | Keeps his TUI | Identity | Effort | Risk |
|---|---|---|---|---|---|---|---|
| **A. Join the shared server, `turn/start`** (recommended) | Yes | Yes, steers | Not a problem: nothing blocks | Yes | `_meta.sessionId` | M | Needs the background server; protocol may change |
| B. `codex queue` / `thread/queue/add` | Yes; not after Esc | No, waits for the turn to end | Not a problem | Yes, up to 10 s late with `--no-daemon` | `_meta.sessionId` | S | Experimental API; the app may not find `codex` on its PATH |
| C. Our own app-server (#74 as written) | Yes | Yes | Not a problem | No, we would need a UI | We create it | L | We own approvals, sessions and upgrades |
| D. Our server, TUI attached with `--remote` | Yes | Yes | Not a problem | Yes, if he starts it our way | `_meta.sessionId` | M | Same gain as A, plus a server to run |
| E. Hooks (today) | Only while Stop listens, up to 1 h | Only after a tool call | Waits behind Stop | Yes | PreToolUse hook | Done | Trust prompts; the turn looks busy |
| F. Codex SDK | Own threads only | Python only | Not a problem | No | We create it | L | A thread open elsewhere is locked ([source][lock]) |
| G. MCP notifications | No | No | – | Yes | – | – | Not supported by Codex |
| H. Nothing, use `/voice` | Yes | Yes | Not a problem | Yes | – | None | Claude and Codex stay separate |

**Why A beats B:**
- `turn/start` is on the stable API surface; the queue needs the experimental
  opt-in.
- One call covers both cases. It starts a turn, or steers the active one
  ([source][startorsteer], [test][steertest]).
- The queue deliberately holds back after the user presses Esc
  ([source][queuesrc]).
- B stays a good fallback for `--no-daemon` sessions, if anyone needs it.

**What A cannot reach:**
- sessions started with `--no-daemon`, `--profile`, `--strict-config` or most
  `-c` overrides ([source][exclusion]);
- the Desktop app, whose server is not open to other clients
  ([#40134](https://github.com/openai/codex/issues/40134),
  [#25914](https://github.com/openai/codex/issues/25914));
- Codex threads inside T3, which runs its own server. The
  [T3 provider](2026-11-28-t3-provider-stage-1.md) covers those.

## 3. Recommended approach

### How it works

1. Codex calls `speak`. Our MCP server reads `_meta.sessionId`, which Codex
   sets and the model cannot. Any `agent_id` the model passes is ignored.
   - It is the root thread's id, the same value today's hooks send, so
     existing tabs keep their keys.
   - If `threadId` differs from `sessionId`, the caller is a subagent and
     becomes a participant.
2. The first call registers the conversation, so a tab appears.
3. He speaks. The daemon connects to
   `app-server-control/app-server-control.sock` in the Codex home folder
   (WebSocket over a Unix socket, owner-only) and sends `turn/start` with the thread id, the
   text and our utterance id as `clientUserMessageId`.
4. Codex shows it as his own message and continues.

We send nothing else in `turn/start`, so the thread keeps its model and
permissions.

**Do not subscribe to threads.** `turn/start` does not need it. A subscriber
keeps the thread loaded after the TUI closes and can be sent approval requests.
Status, name, start and close notifications are broadcast to every client
anyway.

### How it fits the harness contract

A new push delivery class inside the existing `codex` provider, chosen by a
constant like `CLAUDE_DELIVERY`. `allows_hook_pickup = False`: the gateway then
already stops old hooks from draining the queue or holding Stop open, so a user
with both gets each message once.

| What happens | `Receipt` state |
|---|---|
| No socket, or "thread not found" | `unavailable`, with what to do about it |
| Codex rejects the request | `rejected` |
| `turn/start` returns a turn id | `accepted`, with `turn_id` |
| Our `clientUserMessageId` appears in the thread | `confirmed` |
| Timeout or disconnect after sending | `uncertain`: look for the id, never resend |

The attempt is journaled before sending, as `agent-provider-boundary.md`
requires. `websockets` is already a dependency and supports Unix sockets.

**What hooks also did, and what replaces it:**

| Hook job | Replacement | Slice |
|---|---|---|
| Identity | `_meta.sessionId` | 1 |
| Tab before the first `speak` | `thread/loaded/list`, `thread/started` | 2 |
| Activity and end of turn | `thread/status/changed`; tool names are lost | 2 |
| Tab title | `thread/name/updated` | 2 |
| Session ended | `thread/closed`, 60 s after the TUI leaves | 2 |
| Codex quota | `account/rateLimits/read`, on the same connection | 2 |

### Slices

**Slice 0: probe, no product code.** Exit: each question answered and the
JSON-RPC traffic saved as fixtures.
- Does the TUI show a turn started by another client?
- Does a half-typed draft survive it?
- Does mid-turn text reach the model before the turn ends?
- Does it work after Esc?
- Does `_meta.sessionId` arrive in our MCP server?

**Slice 1: the thin first slice.** Codex speaks, a tab appears, he answers by
voice, Codex continues. Covers steps 1–4 above, behind a setting that is off by
default. Minimum Codex 0.157.0; older versions get a clear message.

**Slice 2: presence.** Everything marked 2 in the table.

**Slice 3: default.** Push becomes the default and the plugin stops installing
hooks. Update `docs/codex.md` and the release smoke check.

Stop after slice 1 if that turns out to be enough for him.

### Testing without touching his Codex

- A throwaway `CODEX_HOME` under `/tmp`. The short path matters because macOS
  limits socket path length.
- A local stub that plays the model, set as a custom model provider in that
  home. No sign-in and no quota. Codex's own tests work this way
  ([source][mock]).
- `codex app-server --listen unix://<path>` in the foreground, and the TUI
  attached with `codex --remote unix://<path>`. This starts no background
  server and no updater.
- Unit and contract tests replay the slice 0 fixtures through a fake server on
  a Unix socket. The release job runs the same exchange against a real, pinned
  Codex with the stub model.

### Not worth doing

- More work on the hook path: listen windows, async Stop, better wording.
- Starting or owning Codex sessions (`spawn`), or voice approvals for Codex.
- Desktop or IDE support, until OpenAI lets other clients connect.
- Copying `/voice`, or streaming Codex's text into speech.
- Waiting for MCP notifications. There is no sign of a date.

### Main risks

- **The protocol moves.** The docs say app-server
  ["may change without notice"][commands], and the background server can [update itself][daemon] separately from the
  CLI. Check the server version on connect and say so when a call is refused.
- **The user turns the background server off.** Voice in stops; speaking still
  works. The tab must say why.

## 4. What it means for #72 and today's plugin users

**#72.** `codex-frozen-engine-integration` (14 commits, not merged) does two
things:
- It runs the Codex MCP server and setup from the app's engine instead of
  `uv`. **Every option here needs that**, so it is worth merging.
- It runs the hooks the same way. That becomes the compatibility path. Keep it
  working, add nothing to it.

This plan does not block #72, and #72 does not wait for it.

**People who install the plugin today:**
- Nothing breaks, and hooks stay the default until slice 3.
- Since 0.157.0, hooks and MCP servers run inside the shared server, with the
  environment of whichever terminal started it ([daemon docs][daemon]). So
  `NOISY_STUDIO_LISTENER_PORT` and `NOISY_STUDIO_CODEX_CONFIG` may not be the
  ones from the current terminal. `codex.json` is the reliable setting.
- Likely, not tested: a server restart waits 60 s for running turns by default,
  so it can cut off our hour-long Stop listener.
- `docs/codex.md` still says "tested with 0.153.4".
- At slice 3 they update the app and plugin together. There are no hooks left
  to trust, and typed messages stop waiting behind the listener.

## 5. Questions for the owner

1. **Where do you use Codex: the terminal, the Desktop app or T3?** This plan
   only helps in the terminal. *Default: the terminal. If it is mostly T3,
   skip this and do the T3 provider.*
2. **Merge the #72 branch as it is and freeze the hook path after that?**
   *Default: yes.*

[r149]: https://github.com/openai/codex/releases/tag/rust-v0.149.0
[r155]: https://github.com/openai/codex/releases/tag/rust-v0.155.0
[r156]: https://github.com/openai/codex/releases/tag/rust-v0.156.0
[r157]: https://github.com/openai/codex/releases/tag/rust-v0.157.0
[r163]: https://github.com/openai/codex/releases/tag/rust-v0.163.0
[r166]: https://github.com/openai/codex/releases/tag/rust-v0.166.0
[p47179]: https://github.com/openai/codex/pull/47179
[p39034]: https://github.com/openai/codex/pull/39034
[meta]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core/src/mcp_tool_call.rs#L1723
[mcplog]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/rmcp-client/src/logging_client_handler.rs#L99
[startorsteer]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server/src/request_processors/turn_processor.rs#L806
[steertest]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server/tests/suite/v2/turn_start.rs#L657
[queuesrc]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/ext/queue/src/service.rs#L586
[exclusion]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/tui/src/daemon_startup.rs#L74
[lock]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/rollout/src/writer_lock.rs#L83
[voicesrc]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/tui/src/realtime_call.rs#L68
[mock]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server/tests/common/config.rs
[daemon]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server-daemon/README.md
[tssdk]: https://github.com/openai/codex/blob/rust-v0.177.4/sdk/typescript/README.md
[pysdk]: https://github.com/openai/codex/blob/rust-v0.177.4/sdk/python/src/openai_codex/client.py#L256
[t3]: https://github.com/pingdotgg/t3code/blob/main/apps/server/src/provider/codexLaunchArgs.ts
[hooks]: https://learn.chatgpt.com/docs/hooks
[appserver]: https://learn.chatgpt.com/docs/app-server
[commands]: https://learn.chatgpt.com/docs/developer-commands?surface=cli
[voice]: https://learn.chatgpt.com/docs/features/voice
