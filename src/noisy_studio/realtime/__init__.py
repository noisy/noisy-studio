"""Realtime voice sessions: a fast real-time model in front of a conversation's reasoning model.

The daemon owns the microphone, the speaker, the reply queue and the
conversation record; a provider adapter (Grok today) owns its socket, its
event dialect and its quirks. Design and provider research:
~/noisy-labs/research/2026-12-09-realtime-provider-interface.md.

- `events`    - what every provider reports, in one vocabulary.
- `provider`  - the adapter contract: RealtimeProvider / ProviderSession.
- `session`   - LiveSession: one conversation's session and its reply queue.
"""
