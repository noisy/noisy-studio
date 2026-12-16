# Warnings

When something goes wrong, one of two things happens:

- **You can fix it** (no microphone, a refused API key): the dashboard's
  footer names it and says what to do, until it works again.
- **Only we can fix it** (everything else): it goes to a local trail that an
  agent reviews every day. You are not shown it.

Nothing is sent anywhere. Collecting warnings from other users is only a
plan: [2026-12-15-user-diagnostics.md](plans/2026-12-15-user-diagnostics.md).

## The trail

`<config>/logs/warnings.jsonl`, one JSON object per line, at most 1 MB, with
three older files beside it (`.1` to `.3`). Written by
`src/noisy_studio/listener/warning_log.py`:

```json
{"t": 1797349245.869, "version": "3.0.0-beta.3", "kind": "stt_error", "source": "listener.capture", "detail": {"exception": "GrokSTTError", "http_status": 503, "message": "Grok STT request failed"}}
```

| Field | What it is |
|---|---|
| `t` | When, in seconds since 1970 |
| `version` | The app's version |
| `kind` | One of the kinds below; a kind nobody listed is written as `unlisted_warning` |
| `source` | Our module that raised it, or `dashboard` |
| `detail` | Any of the fields below; `{}` when nothing in the text was recognised |

| Detail field | What it is |
|---|---|
| `exception`, `cause` | Exception class names: the one raised, and the one behind it |
| `errno` | The system's error code, such as `ENOSPC` (disk full) |
| `http_status` | 400 to 599 |
| `message` | A sentence from our own code, from the list in `warning_log.py` |
| `action` | What you tried, from the dashboard's own labels ("Replay") |
| `failing` | Which of our live checks failed |
| `role`, `from`, `to` | A card that changed in an impossible way: whose, and between which states |
| `line` | For an exception nobody caught: the line in `source` |

**A warning's own text is never written.** It can quote your words, a path, a
conversation's name or a key. The detail is built from lists: text that
matches an entry becomes that entry, and the rest is left out.

The `/logs` page and the daemon's own output still show the full text. Treat
them as private.

## Daily review

```sh
uv run --frozen python tools/warnings_report.py <config folder>/logs/warnings.jsonl
```

It prints how many of each kind per day and the most frequent details. Look
for a kind that is new or growing, then fix the cause. If it is not a failure
at all (cutting a clip was one, dictating was another), stop reporting it.

## What counts as what

The footer's problems live in `src/noisy_studio/listener/attention.py`, their
words in `dashboard/src/attention.ts`. Each closes by itself.

| Problem | Opens when | Closes when | Button |
|---|---|---|---|
| No microphone | no input device can be opened | sound arrives | Settings › Audio |
| Microphone is silent | reopening it did not bring sound back | sound arrives | Settings › Audio |
| API key refused | a speech call gets HTTP 401, 403 or "Incorrect API key" | that direction works again, or the live checks pass | Settings › System |
| History not saved | the history file cannot be written | a save succeeds (tried every 5 s) | none |
| Settings not saved | the settings file cannot be written | a save succeeds (tried every 5 s) | none |
| Shortcuts are off | Input Monitoring is missing and you picked a key, or the keys could not be started | the permission is there, or the keys start | Settings › Hotkeys |
| Dictation is off | Accessibility is missing and a dictation key is set | the permission is there | Settings › Hotkeys |
| A shortcut is off | a saved shortcut could not be read | you pick its key again | Settings › Hotkeys |

By kind. Every one of these goes to the trail; the last column says when the
footer speaks up too.

| Kind | What happened | In the footer |
|---|---|---|
| `mic_error` | The microphone could not be opened, or went silent. Once per outage, not per retry: while the Mac sleeps every retry fails | When there is none, or it stays silent. Not while the system's default stands in for yours |
| `stt_error`, `speak_error` | Recognition or speech failed | When the key was refused. Otherwise the message's card shows it |
| `history_save_error` | History could not be saved | Yes |
| `settings_error` | Settings could not be saved, or a saved one was damaged | When saving fails, or a shortcut is off |
| `hotkey_error` | Shortcuts could not be started | Yes |
| `dictation_error` | Dictation was refused or could not paste | When the permission is missing |
| `speak_retry` | Speech failed once and was tried again | No |
| `credentials_rejected`, `credentials_check`, `credentials_error` | A new key failed its checks | No: the key form says so |
| `voice_identity_error` | An agent spoke without its hook | No: the agent is told |
| `delivery_storage_error` | A delivery receipt could not be saved | No |
| `realtime_error` | A real-time session could not start, or its clock failed | No |
| `unhandled_exception` | A bug ended a thread, a request or a background job | No |
| `command_error`, `preference_error`, `character_save_error`, `tab_switch_failed`, `tab_restore_failed` | The daemon refused something you clicked, or did not confirm it | No: the notice above the footer, or the form, says so |
| `devices_error` | The list of microphones could not be refreshed | No |
| `machine_violation` | A card changed in a way the chat machine cannot explain | No |

The dashboard posts the last three rows, and `credentials_error`, to
`POST /warnings`. While the service is offline nobody can take them, so a
refusal for that reason is not in the trail.

## Adding a warning

1. Call `state.add_event("<something>_error", "<Sentence>: {data}")`. Put the
   fixed words first and the data after them.
2. Add the kind and the fixed words to `warning_log.py`. A test fails until
   you do.
3. Can the user fix it, and can the daemon tell when it is fixed? Only then
   add it to `attention.py` and `attention.ts`.
