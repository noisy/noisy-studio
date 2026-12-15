"""HTTP compatibility boundary for lifecycle-hook clients.

Hook formatting, identity injection instructions and polling decisions belong
here; the shared HTTP server only dispatches requests and persists app settings.
"""
from __future__ import annotations

import time
from dataclasses import asdict
from typing import TYPE_CHECKING

from noisy_studio import harness
from noisy_studio.harness import delivery_log
from noisy_studio.harness.provider import Registration

if TYPE_CHECKING:
    from noisy_studio.listener.state import ListenerState

_ADAPTERS: dict[str, harness.Harness] = {}


def _adapter(name: str) -> harness.Harness:
    if name not in _ADAPTERS:
        _ADAPTERS[name] = harness.get(name)
    return _ADAPTERS[name]


def _apply_harness_event(
    state: ListenerState, name: str, payload: dict, listen_seconds: float | None = None
) -> dict:
    """Run one hook payload through its harness adapter and the registry.

    The registry is the source of truth for tabs; the legacy agent table in
    ListenerState is kept in step (same key) so speech routing, activity and
    the dashboard keep working while they migrate to /status.conversations.
    """
    clock = _Clock()
    adapter = _adapter(name)
    result = adapter.interpret(payload)
    clock.lap("interpret")
    registry = state.conversations
    conversation = registry.apply(name, result, adapter.capabilities)
    key = conversation.key
    clock.lap("registry")
    if result.waiting is not None:
        state.waiting_for_user.apply(key, result.participant, result.waiting)
    state.places.track(registry, key)
    if result.participant is None:
        state.provider_usage.bind(key, payload.get("noisy_studio_usage_scope", ""))
    clock.lap("places_usage")
    provider = registry.providers.get(name)
    if provider is not None:
        connection = payload.get("noisy_studio_connection") if payload.get("hook_event_name") in ("SessionStart", "UserPromptSubmit") else None
        provider.attach(Registration(key, str(payload.get("session_id") or key), connection=connection, participant=result.participant))
        registry._readiness[conversation.harness] = provider.availability
        if not provider.allows_hook_pickup:
            conversation.listener = None
        provider.observe(result.events)
        if connection is not None and result.participant is None and not provider.allows_hook_pickup:
            for speech in state.pending_send(key):
                state.submit_speech(speech)
    clock.lap("provider")
    if conversation.hidden:
        # The user closed this tab. Routine hooks from a still-running
        # session must not resurrect it; only a new session or a new user
        # turn does (registry.apply un-hides on those). Identity and drain
        # rules still apply - closing a tab does not change who speaks.
        return {
            "conversation": key,
            "may_drain": result.may_drain and (provider is None or provider.allows_hook_pickup),
            "speech_identity": result.speech_identity,
            "listener": "none",
            "participant": result.participant,
            "label": conversation.label(),
        }
    already = key in state.agents
    state.register_agent(key, conversation.label())
    clock.lap("register")
    if not already:
        state.add_event("agent", f"'{conversation.label()}' registered ({adapter.label})")
    for event in result.events:
        if event.kind == "activity" and event.participant is None:
            state.set_activity(key, event.detail)
        elif event.kind == "turn_ended":
            state.set_activity(key, "")
        elif event.kind == "title_changed" and event.title:
            state.register_agent(key, event.title)
    response = {
        "conversation": key,
        "may_drain": result.may_drain and (provider is None or provider.allows_hook_pickup),
        "speech_identity": result.speech_identity,
        "listener": result.listener if provider is None or provider.allows_hook_pickup else "none",
        "participant": result.participant,
        "label": conversation.label(),
    }
    clock.lap("events")
    if (payload.get('hook_event_name') == 'UserPromptSubmit' and result.participant is None
            and isinstance(payload.get('noisy_studio_connection'), dict)
            and payload['noisy_studio_connection'].get('hook_protocol') == 2
            and provider is not None and provider.accept_wake(key, payload.get('prompt'))):
        picked_up = drain(state, key, None)
        response['wake_delivery'] = picked_up.get('delivery')
        response['suppress_empty_wake'] = not bool(picked_up.get('delivery'))
    if (payload.get("hook_event_name") == "PostToolUse" and result.participant is None
            and provider is not None and not provider.allows_hook_pickup):
        response["nudge"] = state.pop_due_nudge(key)
    if (payload.get("hook_event_name") in ("SessionStart", "UserPromptSubmit")
            and result.participant is None and provider is not None and provider.registration_context):
        response["registration_context"] = provider.registration_context
    if response["listener"] in ("start", "poll"):
        window = adapter.capabilities.max_idle_seconds
        if listen_seconds is not None and window:
            # The hook may shorten (never lengthen) the harness window - a
            # Codex user picks how long the synchronous Stop holds the turn.
            window = max(0.0, min(float(listen_seconds), window))
        if window is not None and window <= 0:
            response["listener"] = "none"  # idle listening disabled by the hook
        else:
            response["listener_id"] = registry.listener_started(key, window=window)
            response["listen_seconds"] = window
            response["harness"] = name
    clock.lap("listener")
    _record_event(payload, key, provider, response, clock)
    return response


class _Clock:
    """Where one hook event's time goes, in ms per step - the hooks give up after a second."""

    def __init__(self) -> None:
        self._start = self._last = time.perf_counter()
        self.laps: dict[str, float] = {}

    def lap(self, name: str) -> None:
        now = time.perf_counter()
        self.laps[name] = round((now - self._last) * 1000, 1)
        self._last = now

    @property
    def total(self) -> float:
        return round((time.perf_counter() - self._start) * 1000, 1)


def _record_event(payload: dict, key: str, provider, response: dict, clock: _Clock | None = None) -> None:
    """Which way this hook was sent: drain itself, listen, or leave it to the provider."""
    delivery_log.record(
        "hook_event",
        event=payload.get("hook_event_name"), tool=str(payload.get("tool_name") or "")[-24:],
        conversation=delivery_log.short(key), session=delivery_log.short(payload.get("session_id")),
        provider=type(provider).__name__ if provider is not None else None,
        hook_pickup=provider.allows_hook_pickup if provider is not None else None,
        socket_given=isinstance(payload.get("noisy_studio_connection"), dict) and bool(payload["noisy_studio_connection"].get("socket")),
        identity=bool(response.get("speech_identity")), may_drain=response.get("may_drain"),
        listener=response.get("listener"), listener_id=response.get("listener_id"),
        wake_delivery=bool(response.get("wake_delivery")) if "wake_delivery" in response else None,
        ms=clock.total if clock else None, laps=clock.laps if clock else None,
    )


def _render_for(state: ListenerState, key: str, messages: list[str], moment: str) -> dict | None:
    conversation = state.conversations.get(key)
    if conversation is None:
        return None
    try:
        adapter = _adapter(conversation.harness)
    except KeyError:
        return None
    delivery = adapter.deliver(messages, moment, conversation.addressee())  # type: ignore[arg-type]
    return {
        "context": delivery.context,
        "system_message": delivery.system_message,
        "exit_code": delivery.exit_code,
    }


def _render_delivery(state: ListenerState, key: str, transcripts: list[dict], moment: str) -> dict | None:
    if not transcripts:
        return None
    return _render_for(state, key, [t["text"] for t in transcripts], moment)


def _stand_down(agent: str | None, listener_id: str | None, reason: str) -> dict:
    delivery_log.record("drain_stand_down", conversation=delivery_log.short(agent), listener_id=listener_id, reason=reason)
    return {"transcripts": [], "nudge": None, "stand_down": True}


def drain(state: ListenerState, agent: str | None, listener_id: str | None) -> dict:
    provider = state.conversations.providers.for_conversation(agent or "")
    if agent is None and any(not state.conversations.providers.for_conversation(key).allows_hook_pickup
                             for key in state.conversations.keys()
                             if state.conversations.providers.for_conversation(key) is not None):
        return _stand_down(agent, listener_id, "no conversation named; a provider delivers")
    if provider is not None and not provider.allows_hook_pickup:
        return _stand_down(agent, listener_id, "the provider delivers, not hooks")
    if listener_id and not state.conversations.listener_alive(agent or "", listener_id):
        return _stand_down(agent, listener_id, "listener replaced or gone")
    conversation = state.conversations.get(agent or "")
    hidden = bool(conversation and conversation.hidden)
    # Even an unnamed legacy poll can collect journaled speech. Group by
    # original provider so each claim and receipt goes to the same journal.
    batches = {}
    for speech in state.pending_pickup(agent, touch=not hidden):
        owner = state.conversations.providers.for_conversation(speech.conversation)
        batches.setdefault(owner, []).append(speech)
    claimed = set()
    try:
        for owner, batch in batches.items():
            claimed.update(owner.prepare_hook_pickup(batch) if owner else batch)
    except Exception:
        return {"transcripts": [], "nudge": None, "stand_down": True}

    picked = state.drain(agent, touch=not hidden, claimed=claimed)
    transcripts = [asdict(t) for t in picked]
    delivered = {t.speech() for t in picked}
    for owner, batch in batches.items():
        if owner is None:
            continue
        completed = [speech for speech in batch if speech in delivered]
        if not completed:
            continue
        for speech in completed:
            state.update_utterance(speech.utterance_id, delivery_state='confirmed',
                                   delivery_detail='Handed to the receiving hook.')
        try:
            owner.complete_hook_pickup(completed)
        except Exception:
            # The pre-pickup claim is already durable; never replay on failure.
            state.add_event('delivery_storage_error', 'Hook pickup completed; its final receipt could not be saved')
    nudge = state.pop_due_nudge(agent) if agent else None
    moment = "wake" if listener_id else "mid_turn"
    if transcripts:
        delivery_log.record(
            "drain_handout", conversation=delivery_log.short(agent), listener_id=listener_id, moment=moment,
            utterances=[t["utterance_id"] for t in transcripts],
            provider=type(provider).__name__ if provider is not None else None,
        )
    return {
        "transcripts": transcripts,
        "nudge": nudge,
        "stand_down": False,
        "delivery": _render_delivery(state, agent or "", transcripts, moment),
    }
