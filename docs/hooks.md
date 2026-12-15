# Agent hooks

Claude's plugin manifest routes lifecycle events through `hooks/native.sh hook`.
The launcher finds the installed Noisy Studio Engine bundle and enters its
`--integration hook` mode. Source development can call `hooks/claude_hook.py`
directly. Both execute the same adapter and shared harness flow.

The app owns audio capture/playback. Hooks only register sessions, report
activity, attach trusted identity to speech tools, and deliver queued input.
Claude incoming voice now uses the registered inbox; see [inbox delivery](claude-inbox-delivery.md). The retained hook voice-delivery implementation is inactive by default. Hooks default to the app on 9765; an explicit listener-port override selects
development. They do not launch an audio daemon.

| Event | Responsibility |
| --- | --- |
| SessionStart | Register the conversation and inherited inbox endpoint |
| UserPromptSubmit | Refresh activity and re-register the inbox after daemon restart |
| PreToolUse | Report activity and bind speech-tool calls to trusted session identity |
| PermissionRequest | Report that a permission prompt is open; never answer it |
| PostToolUse | Report activity; socket mode never drains voice |
| SubagentStart / SubagentStop | Track child-agent lifecycle |
| Stop | Report turn completion; socket mode starts no listening hook |
| SessionEnd | Invalidate the session endpoint |

PreToolUse of AskUserQuestion or ExitPlanMode, and PermissionRequest, also tell
the daemon that the agent waits for the user; `/status` reports it as
`waiting_for_user`. What can and cannot be detected, and what Claude Code sends
when, is in [the research note](research/2026-12-15-blocked-agent-detection.md).

The session ID is the routing identity. Display labels and transcript paths are
not interchangeable with it. The daemon's harness contract resolves parent
and child identities and owns the queues. Unsafe labels are sanitized before
display; a fallback label does not alter the session's routing identity.

Hook stdout is host protocol output, stderr carries wake messages when the
host requires them, and exit codes must survive the launcher unchanged.
Missing app or unreachable daemon must not break ordinary coding. A speech
call with a conflicting identity must not be routed to somebody else's tab.

Configure one hook set per host session and restart sessions after changing
integration endpoints. To verify delivery, ask for speech, respond aloud, and
check the intended tab. Inspect only non-sensitive status fields when debugging.
[Codex](codex.md) uses its own host adapter and idle-listening timeout.
