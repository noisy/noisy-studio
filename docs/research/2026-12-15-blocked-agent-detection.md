# Detecting an agent that waits for you

2026-12-15. **Yes, for the case that hurts.** A question with options, a plan to
approve and a permission prompt each send a hook event the moment they appear,
with their text. The app now shows them. An open menu (`/mcp`, `/config`) sends
nothing, so it cannot be detected through hooks.

How each fact is known:

- **[live]** two short Claude Code 2.1.347 sessions on macOS, 2026-12-15, in a
  throwaway project with hooks that only wrote to a file. Four recordings are
  in `tests/fixtures/harness/claude-hooks/`.
- **[docs]** the [Claude Code hooks reference][hooks], read 2026-12-15.
- **[source]** Codex source at tag `rust-v0.177.4`.
- **[issue]** a report on GitHub, not reproduced here.

## What Claude Code sends

| State | Events, in order | What the payload has |
|---|---|---|
| `AskUserQuestion` | `PreToolUse`; `PermissionRequest` 0.1 s later; `Notification` after 6 s [live] | Every question with its options, in the first two. `Notification` only says "Claude needs your permission" |
| …answered | `PostToolUse` at once [live] | The answers |
| `ExitPlanMode` | The same three [live] | The whole plan and its file path |
| …approved | `PostToolUse` at once [live] | |
| …"Tell Claude what to change" | Nothing for that call. The next event is the agent's next tool [live] | |
| Permission prompt | `PreToolUse`, `PermissionRequest` 0.1 s later, `Notification` after 6 s [live] | Tool name and input. `PermissionRequest` has no `tool_use_id` |
| …approved | **Nothing** until the tool ends, then `PostToolUse` [live] | |
| Any of them, Esc or "No" | Only `Interrupt`: no `PostToolUse`, no `Stop` [live] | `reason: "permission_denied"` |
| MCP elicitation | `Elicitation`, then `ElicitationResult` [docs]; not tried | Server, message, requested fields |
| Idle prompt | `Notification` `idle_prompt`, about 60 s after the turn [docs] | Text only. The daemon already knows from `Stop` |
| `/mcp`, `/config` opened and closed | **Nothing** [live] | |

- **`Notification` is a poor signal.** It comes 6 s late, has no details, and
  gives a question the same type as a permission ([#74052][i74052]). Versions
  2.1.141 to 2.1.143 sometimes did not send it ([#58909][i58909],
  [#59908][i59908]) [issue].
- **`Interrupt` is new in 2.1.335** ([changelog][changelog]). The changelog says
  2.1.331 and older open a dialog at start when a settings file names a newer
  event, and that before 2.1.101 an unknown event made Claude Code ignore the
  whole settings file. So the plugin does not register it yet.
- **`PermissionRequest` is safe to register**: it exists since 2.0.45. The
  dialog appears while the hook still runs [live], so it adds no delay.

## What Noisy Studio receives

`hooks/claude_hook.py` forwards the whole payload of every registered event to
`POST /harness/event`. The gateway read only the tool name and one line of input.

| Event | Before | Now |
|---|---|---|
| `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`, `SessionStart`, `SessionEnd`, `SubagentStart`, `SubagentStop` | Registered | Same |
| `PermissionRequest` | Not registered | Registered; the hook prints nothing, so it decides nothing |
| `Interrupt` | Not registered | Understood if it comes, not registered |
| `Notification`, `Elicitation`, `PostToolUseFailure` | Not registered | Same |

`claude_hook.py` needed no change.

## Codex

- **Questions.** `request_user_input` is an ordinary function tool without a
  hook opt-out, so `PreToolUse` and `PostToolUse` carry it under that name
  ([handler][codexask], [registry][codexreg]) [source]. Both are registered, so
  the app handles it. Not yet seen live.
- **Approvals.** Codex has `PermissionRequest` too ([docs][codexhooks]). It is
  not registered: changing a hook makes every user review and trust the hooks
  again. Do it together with the next change to `hooks/codex.json`.
- **Without hooks.** A client of Codex's app-server can be sent approval
  requests; see [the plan](../plans/2026-12-15-codex-without-hooks.md).

## Can a hook answer?

Yes, officially.

- **A question.** A `PreToolUse` or `PermissionRequest` hook returns "allow" with
  `updatedInput`: the original `questions` plus `answers`, which maps each
  question's text to the chosen label or to free text ([docs][hooks],
  [format][sdk]). `PreToolUse` supports it since 2.1.85.
- **A plan** needs "allow" with `updatedInput` as well. The docs give no example.
- **A permission.** `PermissionRequest` returns allow or deny, and can add a
  permanent rule.
- **Codex** can allow or deny. It refuses `updatedInput` on `PermissionRequest`,
  so a hook cannot answer a Codex question that way.

Two risks:

- A hook that returns `updatedInput` for every tool can empty the answers of a
  question ([#15400][i15400]) [issue]. Ours returns it only for our own speech
  tools.
- Whether a late answer from a hook closes a dialog that is already on screen is
  not tested. The docs say it for a host ("whichever decides first applies"),
  not for the terminal.

## Case by case

| Case | Detectable? | Signal | What the app shows | Answer from Noisy Studio? |
|---|---|---|---|---|
| Question with options | **Yes** | `PreToolUse` `AskUserQuestion` | "Asks you: … (A / B / C)" | Possible later |
| Plan approval | **Yes** | `PreToolUse` `ExitPlanMode` | "Plan to approve: title" | Possible later, not documented well |
| Permission prompt | **Yes** | `PermissionRequest` | "Needs your permission: Bash · …" | Possible later; risky by voice |
| …already approved, command running | **No** | none | Still "Needs your permission" until it ends; the card says so | |
| Esc or "No" | Late | `Interrupt`, not registered | Clears at your next message | |
| Codex question | Yes, by source | `PreToolUse` `request_user_input` | As a question | Not through hooks |
| Codex approval | Yes, not built | `PermissionRequest` | Nothing yet | Allow or deny only |
| MCP elicitation | Yes, not built | `Elicitation` | Nothing yet | Possible later |
| Open menu (`/mcp`, `/config`) | **No** | none | Nothing | No |

## What the first version does

- **Daemon.** `harness/blocking.py` reads the payload.
  `listener/waiting_for_user.py` keeps what is open, and `/status` reports it as
  `waiting_for_user`.
- **A wait ends** with the very call that asked, a new prompt, the end of the
  turn or the session, or after 12 hours. A new tool step more than 10 s after
  the question ends it too, because some answers send no event.
- **The first second is not shown**, so a call another hook approves at once
  does not flash or beep.
- **Dashboard and widget.** An amber "?" and the question on the row, a card in
  the open conversation and in the widget, one sound with its own switch.

Known gaps:

- After Esc the row stays amber until you write or speak to the agent.
- A restart of the daemon forgets open questions.
- A settled conversation stays silent.
- If a tool fails after you approved it, the wait ends at the agent's next step.

## Plan: answering from the app

**Way 1, recommended for questions.** The `PermissionRequest` hook for
`AskUserQuestion` waits for the app. You pick an option in the card, or say
"two" or free text; the app repeats the choice, and the hook returns it. The
terminal dialog stays usable meanwhile. First test that a late answer closes the
dialog. The work:

- one more reply kind in `hooks/_hook_flow.py`;
- a longer timeout for that hook;
- one route for the answer;
- the buttons on the card.

**Way 2, fallback.** `PreToolUse` waits for the app and answers before the dialog
appears. It is documented, but nothing shows in the terminal while it waits.

**Permissions and plans.** Speech is recognized with errors, another voice in the
room can say "yes", and an approval cannot be taken back. So: a click only, with
the full command on screen, never "always allow". Refusing by voice is safe.

Decisions for the owner:

1. **Should questions be answerable from the app?** Default: yes, by click and by
   voice, Way 1.
2. **May a permission or a plan be approved from the app?** Default: by click
   only, with the full command visible; voice may only refuse.

[hooks]: https://code.claude.com/docs/en/hooks
[sdk]: https://code.claude.com/docs/en/agent-sdk/user-input
[changelog]: https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md
[i74052]: https://github.com/anthropics/claude-code/issues/74052
[i58909]: https://github.com/anthropics/claude-code/issues/58909
[i59908]: https://github.com/anthropics/claude-code/issues/59908
[i15400]: https://github.com/anthropics/claude-code/issues/15400
[codexhooks]: https://learn.chatgpt.com/docs/hooks
[codexask]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core/src/tools/handlers/request_user_input.rs
[codexreg]: https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/core/src/tools/registry.rs
