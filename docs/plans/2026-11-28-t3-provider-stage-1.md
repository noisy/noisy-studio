# T3 provider, stage 1

Status: decided 2026-11-28, not started. **First stop: pairing**, which needs
Krzysztof at the machine (`t3 pair`). Nothing below runs before that.

## Goal

Noisy Studio talks to T3 threads as a paired client, the way the T3 mobile
app does, instead of only listening through hooks:

1. A spoken message lands in the thread as the user's own message.
2. The assistant's text arrives as it is written, so speech can start before
   the turn ends.
3. A request for approval reaches us, gets announced, and can be answered by
   voice.

Hooks stay as the compatibility mode: sessions started outside T3 keep
working exactly as today.

## What the research established (2026-11-27, read from T3 source, not tested)

| Need | Through T3's MCP tools | Through the WebSocket, like mobile |
|---|---|---|
| Message as the user | Partly: T3 adds a note saying the message came through tools, not from the user | Yes: `createdBy: "user"`, no note |
| Answer an approval | No: we only see that a request exists | Yes: the `runtime-request.respond` command |
| Text while it is written | No: only turn stages | Yes: `orchestration.subscribeThread` streams it |

Names checked again on 2026-11-28 in the 2026-11-08 source clone
(`~/noisy-labs/research/2026-11-08-t3code-src`):
- `packages/contracts/src/orchestrationV2.ts` defines the
  `orchestration.subscribeThread` and `orchestration.dispatchCommand` methods,
  the `runtime-request.respond` command, the `runtime-request.updated` event,
  and `createdBy` on messages.
- T3 ships its own client library, `packages/client-runtime` (TypeScript).

**Untested:** how Claude's safety classifier treats a message sent this way.
The table above is a reading of the code.

**Risk:** this API is not published and T3 makes no promise to keep it
stable. T3 is a weekly-changing beta. We pin the T3 version and use their
`client-runtime` rather than speaking the protocol ourselves.

## Shape

- **A bridge process in TypeScript**, built on `client-runtime`, owns the
  WebSocket session. It talks to the daemon over a local HTTP/WebSocket port,
  like the dashboard does. Reimplementing the protocol in Python would mean
  chasing T3's schema changes by hand.
- **A `t3` provider on the daemon side** implements the existing provider
  contract (`docs/agent-provider-boundary.md`: `Speech` in, `Receipt` out,
  `Availability`). It is a push implementation. The contract already asks a
  push implementation to persist attempt state before I/O and to never
  blindly resend an uncertain attempt.
- **One owner per conversation.** A Claude session started from T3 can
  also be reached by our hooks. The registry must bind a conversation to
  exactly one provider, or a message is delivered twice.
- **Credentials.** The pairing credential goes to the secret store
  (`managing-secrets`: Bitwarden through `kc`, macOS Keychain as legacy).
  Never in a config file and never in the repo.

## Steps

0. **Pairing (Krzysztof).** Run `t3 pair` on this Mac and decide where the
   credential lives. Also choose whether the XPS gets paired, so work
   continues when the Mac is off.
1. **Spike in a scratch thread** (about a day). From a throwaway script:
   connect, subscribe to a new scratch thread, send one message, and record
   the streamed events to a fixture file. Trigger one approval in that
   thread and record the request. **Never answer a real approval** in
   someone's working thread. Exit: fixtures for message, text stream and
   approval request, plus the classifier's behaviour on a harmless command
   that needs approval.
2. **Bridge skeleton.** Connect, reconnect with backoff, subscribe to the
   threads the daemon asks for, and forward events. Pin the T3 version and
   fail visibly on an unknown version.
3. **Daemon provider.** `t3` provider and registry mapping between T3
   threads and conversations. Contract tests use the step 1 fixtures
   through the fake push harness.
4. **Voice in.** A transcript becomes a user message in its thread, and the
   receipt follows the core's states (queued, sent, confirmed).
5. **Voice out.** Streamed assistant text is chunked into sentences and
   queued for speech, behind the same turn-taking rules as today.
6. **Approvals.** Announce the request, accept a spoken yes or no, send
   `runtime-request.respond`, and show it on the dashboard. Anything not
   understood stays unanswered.
7. **Rollout.** Behind a setting, off by default. Hooks stay the default
   until stage 1 has run on real work for a week.

## Done when

- A spoken message to a T3 thread arrives as the user's, with no note added.
- Speech starts while the turn is still being written.
- A scratch-thread approval can be answered by voice end to end.
- Turning the setting off returns every conversation to hooks with no
  restart and no lost message.

## Estimate

One to two weeks after pairing. This is an estimate, not a measurement; the
spike in step 1 is where it gets checked.

Later stages, from the 2026-11-27 architecture deck: split the daemon into a
core and audio endpoints (Mac, phone), then the fork decision gate.
