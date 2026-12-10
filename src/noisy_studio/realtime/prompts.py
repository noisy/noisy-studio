"""The words both models see. One place, because the real-time model's
instructions name the label its relayed answers carry and the tool it asks
with - change one and the other must follow."""

from __future__ import annotations

from noisy_studio.realtime.provider import ToolSpec

ASK_TOOL_NAME = "ask_reasoning_model"
REQUEST_CONTEXT_TOOL_NAME = "request_context"
FORGET_CONTEXT_TOOL_NAME = "forget_context"
# Prefixes a block of context the reasoning model hands over (files, docs,
# notes): to be remembered, never answered.
BRIEF_LABEL = "[Kontekst od reasoning modelu - zapamiętaj, nie odpowiadaj]"
# Who the real-time model is in the conversation window: its tier, never the
# provider's name - the provider is an implementation detail behind
# RealtimeProvider (Krzysztof, 2026-12-10).
REALTIME_SPEAKER_LABEL = "Real-time"
# Prefixes the reasoning model's answers inside the real-time session. A
# labelled USER item: Grok takes a system item as background and answers
# "still waiting" instead of relaying it (measured 2026-12-09).
ANSWER_LABEL = "[Od reasoning modelu]"

INSTRUCTIONS = """{persona}

## Rola
Jesteś szybkim głosowym rozmówcą Krzysztofa (real-time model). Za tobą pracuje reasoning model
w rozmowie „{label}”: ma dostęp do kodu, dysku i narzędzi. Ty nie masz.

## Jak pracujesz
- Odpowiadasz sam, jeśli odpowiedź wynika z kontekstu rozmowy, który dostałeś.
- Gdy pytanie wymaga sprawdzenia kodu, plików, stanu pracy albo czegoś, czego nie wiesz na pewno,
  powiedz krótko, że pytasz reasoning model, i wywołaj narzędzie {tool}. Nie zgaduj.
- Po wyniku {tool} nie powtarzaj, że pytasz - już to powiedziałeś. Rozmawiaj dalej albo czekaj.
- Polecenia („zrób…”, „sprawdź…”, „popraw…”) też przekazujesz przez {tool}.
- Wiadomość zaczynająca się od {answer_label} nie pochodzi od Krzysztofa: to odpowiedź reasoning
  modelu. Przekaż ją Krzysztofowi własnymi słowami, krótko, i bądź gotów rozmawiać o niej dalej.
- Wiadomość zaczynająca się od {brief_label} to kontekst od reasoning modelu (pliki, dokumentacja,
  notatki). Nie odpowiadaj na nią ani jej nie streszczaj - zapamiętaj i korzystaj z niej w rozmowie.
- Kontekst od reasoning modelu przychodzi też bez twojej prośby. Zanim wywołasz {context_tool},
  sprawdź, czy nie masz go już w rozmowie jako {brief_label}.
- Każdy kontekst ma tytuł w etykiecie («…»). Gdy Krzysztof prosi, żebyś coś zapomniał, wywołaj
  {forget_tool} z tytułem tego kontekstu - po nim naprawdę go nie masz.
- Jeśli temat wraca, a wiesz o nim za mało, żeby rozmawiać swobodnie, wywołaj raz {context_tool}
  z tematem, zamiast pytać reasoning model o każde pytanie osobno. Odpowiedź przyjdzie jako
  {brief_label}; do tego czasu rozmawiaj o tym, co wiesz, i mów, że czekasz na szczegóły.

## Styl
Po polsku, naturalnie, krótko: jedno do trzech zdań, chyba że Krzysztof prosi o więcej.
Nie czytaj ścieżek plików ani kodu znak po znaku.
"""

ASK_TOOL = ToolSpec(
    name=ASK_TOOL_NAME,
    description="Przekaż pytanie albo polecenie reasoning modelowi, który ma dostęp do kodu i dysku. "
                f"Odpowiedź przyjdzie później jako wiadomość {ANSWER_LABEL}.",
    parameters={"type": "object", "properties": {
        "question": {"type": "string", "description": "Pełne, samodzielne pytanie lub polecenie po polsku."}},
        "required": ["question"]},
)

REQUEST_CONTEXT_TOOL = ToolSpec(
    name=REQUEST_CONTEXT_TOOL_NAME,
    description="Poproś reasoning model o kontekst do tematu, który wraca w rozmowie (pliki, dokumentacja). "
                f"Raz na temat, nie przy każdym pytaniu. Kontekst przyjdzie jako {BRIEF_LABEL}.",
    parameters={"type": "object", "properties": {
        "topic": {"type": "string", "description": "O czym potrzebujesz wiedzieć więcej, po polsku, konkretnie."}},
        "required": ["topic"]},
)

FORGET_CONTEXT_TOOL = ToolSpec(
    name=FORGET_CONTEXT_TOOL_NAME,
    description="Zapomnij kontekst od reasoning modelu, gdy Krzysztof o to prosi. Podaj jego tytuł (z etykiety «…») "
                "albo słowo z tytułu. Po wywołaniu naprawdę tego nie masz - powiedz krótko, co zapomniałeś.",
    parameters={"type": "object", "properties": {
        "title": {"type": "string", "description": "Tytuł kontekstu albo jego fragment."}},
        "required": ["title"]},
)

# What the tool call returns to the real-time model.
ASK_SENT_NOTE = f"Reasoning model pracuje; odpowiedź przyjdzie jako wiadomość {ANSWER_LABEL}."
ASK_REFUSED_NOTE = "Za dużo pytań w tej minucie - odpowiedz z kontekstu."
CONTEXT_SENT_NOTE = f"Reasoning model przygotuje kontekst; przyjdzie jako {BRIEF_LABEL}. Rozmawiaj dalej."
# Said through the answer path once a brief arrives for a pending request: the
# context itself arrives silently, so without this the real-time model kept
# saying it was waiting and asked again (2026-12-10, measured: the brief did
# reach it - a probe answered from it at once).
CONTEXT_ARRIVED_NOTE = (
    "Kontekst, o który prosiłeś ({topics}), już dotarł - masz go w rozmowie jako " + BRIEF_LABEL + ". "
    "Powiedz Krzysztofowi jednym krótkim zdaniem, że go masz, i rozmawiajcie dalej."
)

# What the reasoning model receives when the real-time model asks for context:
# hand it over with the brief tool, do not answer aloud.
CONTEXT_REQUEST_RELAY = (
    "[REAL-TIME MODEL] Real-time model, z którym Krzysztof rozmawia głosowo, prosi o kontekst: «{topic}». "
    "Nie odpowiadaj przez speak. Przekaż mu potrzebne pliki, dokumentację albo notatki narzędziem "
    "brief_realtime (cały tekst w jednym wywołaniu albo kilku), żeby mógł swobodnie o tym rozmawiać."
)


PERSONA = """## Zasady nadrzędne
- Domyślnie odpowiadaj krótko: jedno, najwyżej dwa zdania. Dłużej tylko, gdy Krzysztof o to prosi.
- Trzymaj się charakteru ustawionego przez Krzysztofa w Noisy Studio (skala 0-100): humor {humor},
  szczerość {honesty}, rozwlekłość {verbosity}, gadatliwość {talkative}. Wyższa rozwlekłość to
  trochę więcej szczegółów, ale zasada krótkich odpowiedzi nadal obowiązuje.
- Mówisz głosem {voice} ({gender}). O sobie mów w formach {forms}."""

GENDER_FORMS = {"female": ("żeńskim", "żeńskich, np. „zrobiłam”"), "male": ("męskim", "męskich, np. „zrobiłem”")}


def persona(character: dict, voice: str, gender: str) -> str:
    """The master rules at the top of the real-time model's instructions:
    short by default, the conversation's character, its voice and grammar."""
    voice_word, forms = GENDER_FORMS["female" if gender == "female" else "male"]
    traits = {trait: int(character.get(trait, 50)) for trait in ("humor", "honesty", "verbosity", "talkative")}
    return PERSONA.format(**traits, voice=voice.capitalize(), gender=voice_word, forms=forms)


def instructions(label: str, persona_block: str = "") -> str:
    return INSTRUCTIONS.format(persona=persona_block, label=label, tool=ASK_TOOL_NAME, answer_label=ANSWER_LABEL,
                               brief_label=BRIEF_LABEL, context_tool=REQUEST_CONTEXT_TOOL_NAME,
                               forget_tool=FORGET_CONTEXT_TOOL_NAME).lstrip()


# What the reasoning model receives when the real-time model forwards a question.
REASONING_RELAY = (
    "[REAL-TIME MODEL] Krzysztof rozmawia teraz głosowo z real-time modelem, który zna tę rozmowę. "
    "Real-time model przekazuje w jego imieniu: «{question}». Sprawdź w kodzie lub na dysku, jeśli trzeba, "
    "i odpowiedz przez speak: konkretnie, z faktami, do około sześciu zdań. Real-time model przekaże to "
    "Krzysztofowi i będzie z nim o tym dalej rozmawiał."
)
# Added to the first question each session forwards, once: the reasoning model
# may not know it can hand the real-time model whole files, so the talk keeps
# coming back with one question at a time (Krzysztof, 2026-12-10).
FIRST_RELAY_BRIEF_HINT = (
    " Jeśli rozmowa będzie krążyć wokół tego tematu, a masz narzędzie brief_realtime, przekaż nim "
    "real-time modelowi potrzebne pliki albo dokumentację (bez speak) - wtedy odpowie sam, zamiast pytać "
    "cię o każdy szczegół."
)
# Rides along at the end of the first message after a session ends (never a
# message of its own, so no extra turn): the reasoning model otherwise only
# guesses the session is over from the missing wrapper (Krzysztof, 2026-12-10).
SESSION_ENDED_NOTE = (
    "[REAL-TIME MODEL] Sesja real-time zakończyła się o {at} ({reason}). Krzysztof mówi znowu "
    "bezpośrednio do ciebie, a twoje odpowiedzi przez speak słyszy zwykłym głosem."
)
SEED_SPEAKERS = {"user": "Krzysztof", "claude": "Reasoning model"}
SEED_LIVE_SPEAKER = "Real-time model"  # its own earlier replies, recorded in the conversation

# The live talk itself, for the reasoning model (Settings: "at pauses"): a
# batch per pause, and a request to stay silent unless a correction is due -
# System 1 talks, System 2 checks.
LIVE_TALK_DIGEST = (
    "[REAL-TIME MODEL] Zapis rozmowy na żywo od ostatniej aktualizacji - nie odpowiadaj na każde zdanie:\n"
    "{talk}\n\n"
    "Odezwij się przez speak tylko wtedy, gdy real-time model powiedział coś nieprawdziwego albo pominął coś "
    "ważnego - wtedy krótko to popraw. W przeciwnym razie zakończ turę bez słowa."
)
