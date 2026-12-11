# Real-time: a fast voice model in front of a conversation

A real-time session puts a fast speech-to-speech model in front of a
conversation. Today that model is Grok Voice (`grok-voice-3.0`, xAI); the UI
never names the provider - it says "Real-time". You talk to the
conversation as usual. The **real-time model** answers in about a second from
the conversation's recent history. Anything that needs the code, the disk or
tools it forwards to the conversation's **reasoning model** (Claude Code,
Codex, ...). The reasoning model's spoken answers come back in the real-time
model's voice. Nothing changes for the reasoning model: forwarded questions
reach it as ordinary messages.

Design and provider research:
- `~/noisy-labs/research/2026-12-09-realtime-provider-interface.md`
- `~/noisy-labs/research/2026-12-09-grok-realtime-coding-agent/`

## Using it

- **Start:** the conversation's rail, ⚡ Start real-time (the block under the voice; it has no title - the button names it). The
  session takes the microphone and the conversation's voice. Use a headset:
  there is no echo cancellation.
- **Where you hear it:** the Mac's default output, like every other reply. If
  the default changes during a session (another headset, or Teams sharing a
  screen with sound), the voice moves there within a second.
- **Several conversations:** each can have its own session. The mic follows the
  selected conversation: its session listens, the others wait **parked**.
  - A parked session neither listens nor speaks.
  - Answers that arrive for a parked session wait and are voiced when you come
    back to it.
  - Selecting a conversation without a session gives the mic back to normal
    transcription.
- **End:** ⚡ End real-time (the lit cyan plate shows the session is on) ends the viewed conversation's session.
- **Mute mic** silences the session's input too.
- **Mute all agents** pauses every real-time session (they wait parked) until you
  unmute.
- **What you see:**
  - Header mic slot: cyan "⚡ Real-time" (a mode, not a mute).
  - The conversation's row: a cyan bolt. It is dim when the session is parked
    and amber in its last minute.
  - The conversation log: both sides of the live talk, in narrower and lighter
    bubbles. The real-time model's replies appear under the name "REAL-TIME".
  - Rail meter: estimated context fill, minutes and estimated cost.

## Settings (Settings > Audio)

Both can also sit in the conversation rail's Audio settings (Adjust), where they
read "Real-time idle" and "Reasoning model".

| Setting | Default | What it does |
|---|---|---|
| Real-time closes after | 10 min unused | An unused session closes, because each open one bills. A minute before, a soft two-tone chime plays on the headset and the box shows "Closes in 0:42 unless used · Keep open". Talking, being answered, switching to it or Keep open start the time over. Range 1-60 min (`realtime_idle_minutes`). |
| Real-time end silence | 0.5 s | The pause that ends your turn in a real-time session, separate from Auto's End silence (2 s, at least 0.5 s): real-time has a faster rhythm. Zero is allowed, to try out; it may answer at every breath. Range 0-10 s (`realtime_end_silence_ms`). |
| Real-time talk to the reasoning model | Off | **Off:** the reasoning model sees only what the real-time model forwards. **At pauses:** after 20 s of quiet it also receives the live talk in one batch and speaks up only to correct the real-time model. That costs one reasoning turn per pause (`realtime_delivery`). |

## What happens to the talk

- **Recorded:** every exchange is recorded in the conversation with
  `utterance.live = true`. Records are never delivered to the reasoning model by
  themselves (see "At pauses").
- **Remembered:** a new session starts from the conversation's latest 30 turns
  plus its latest 20 live lines, so it remembers the last session.
- **Interrupted replies:** a reply you cut into is recorded only as far as it
  played, based on the share of its audio that played, and marked interrupted.
- **Reasoning-model answers:** while an answer waits for its session, its
  card reads "queued — waiting for real-time". It settles as "played —
  voiced by real-time" once the real-time model has spoken it through. If the session ends
  first or the provider drops the reply, it goes back to catch-up as unheard.
- **Leaving mid-reply:** if you switch away or press Mute all agents during a
  reply, the reply is cancelled and its unheard tail is dropped. The record is
  cut to what played. An answer it was voicing is voiced again, in full, when
  you come back.
- **The reasoning model learns a session ended:** the first message you send after a session ends carries a note at its end ("the real-time session ended at 20:51 (reason)"). It is never a message of its own, so it costs no extra turn, and it is not shown on your card. Starting the session again before you say anything takes the note back.
- **Sessions ending by themselves:** a session can end on its own: unused, at
  the cap, or closed by the provider. Before its speaker closes, a low
  two-tone cue plays on the headset, so you know the mic went back to normal
  transcription.
- **Microphone reopened:** reopening the microphone (a stalled stream, a
  device change, picking another mic) ends every real-time session first. The
  audio system is reset then, and a session would be left billed with no
  sound. Start it again with one click.

## What the real-time model knows

- **At the start:** the conversation's latest turns, its earlier live talk, and every brief the reasoning model gave this conversation.
- **Master rules on top:** short answers by default, plus the conversation's character from Noisy Studio (humor, honesty, verbosity, talkative) and its voice, with the matching Polish grammar ("zrobiłem"/"zrobiłam"). Changing the sliders or the voice updates an open session at once, with no restart.
- **Briefs:** the reasoning model can hand the session context at any time with the MCP tool `brief_realtime`: files, module docs, notes, each with a short title. The session remembers a brief and never answers it aloud. Every brief is its own item in the model's conversation (labelled with its title), so it can be taken back. Briefs are kept for the conversation (up to 200k characters, the oldest give way), and the next session starts with each of them.
- **Forgetting:** say "forget the context about X" and the real-time model calls `forget_context(title)`; the dashboard can also forget one (`POST /realtime/context/forget {agent, id}`). A forgotten brief leaves the open session's context (Grok deletes the item; probed 2026-12-10: the model then no longer knows it) and is not given to the next session.
- **What the window holds:** each session's report (`realtime_sessions[...].context_parts`) breaks the estimate down into instructions, the history it started from, each brief by title, and the talk since.
- **Brief budget:** briefing is planned, not pasted. Every answer of `brief_realtime` says how much of the window (~128k tokens) is used. A brief over ~20k tokens, or one that would take the window past half, is refused unless the reasoning model passes `large=True` (the numbers live in `realtime/budget.py`; the tool's description is built from them), so a big paste is a deliberate choice. The tool's description lists the strategies: brief the relevant part, start small, prefer summaries with paths, and keep briefs well under half the window.
- **First question hint:** the first question a session forwards also tells the reasoning model that it can hand over whole files with `brief_realtime`. Only the first one does.
- **Asking for context:** when a topic keeps coming up and it knows too little, the real-time model calls `request_context(topic)` once instead of forwarding every question. The reasoning model answers with a brief, not with `speak`.
- **Live captions:** your words appear in the conversation as you speak. They come from Grok's `grok-transcribe`, with Settings > Language as the hint.
- **Listening hum:** while a session holds the microphone, the listening hum plays the whole time.

## Cost and limits (Grok)

- **Billing:** $0.08 per minute. While a session listens (server VAD), every open
  minute is billed, silence included: about $4.80/h. A parked session switches
  listening off; per xAI's docs it is then billed only for audio sent and
  received. That rests on the docs, not on an invoice.
- **Meter:** the cost on the meter is an estimate from minutes. Grok reports no
  usage, so the context figure is an estimate from the text that went in
  (~3 characters per token, out of ~128k tokens).
- **Hard cap:** 60 minutes per session.

## Code

- `src/noisy_studio/realtime/`: provider-neutral core.
  - `events.py`: normalized events.
  - `provider.py`: the adapter contract.
  - `session.py`: `LiveSession` - one reply at a time, answers held for a quiet
    moment, barge-in, forwarded questions, recording, parking.
  - `grok.py`: the Grok adapter.
  - `prompts.py`: the words both models see.
  - `audio.py`: resampling and the chime.
- `src/noisy_studio/listener/live_sessions.py`: the daemon side. The capture loop
  feeds it the mic frames (no second microphone). `speech.py` hands it the
  conversation's speech (`state.relay_to_live_session`). Its ticker moves the
  mic, warns, closes and batches.
- `src/noisy_studio/listener/live_speaker.py`: its own output stream, outside
  the echo-muting playback queue, so the user can interrupt. It follows the
  Mac's default output (`default_output.py` reads it from CoreAudio: PortAudio
  only learns it when it initializes).
- HTTP:
  - `POST /realtime {agent, on}` starts or wakes a session, or ends it (no
    agent: all).
  - `POST /realtime/keep {agent}`: Keep open.
  - Status:
    - `realtime_agent`: the mic's session;
    - `realtime_sessions`: every session's state, meter and `closing_in`;
    - `realtime_idle_minutes` and `realtime_delivery`.

A second provider (OpenAI Realtime, Gemini Live) is a new adapter behind
`RealtimeProvider`. The research note lists their differences: OpenAI needs
24 kHz input and has truncate and real usage; Gemini reconnects about every
10 minutes.
