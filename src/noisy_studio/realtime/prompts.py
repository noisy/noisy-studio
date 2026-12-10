"""The words both models see. One place, because the real-time model's
instructions name the label its relayed answers carry and the tool it asks
with - change one and the other must follow."""

from __future__ import annotations

from noisy_studio.realtime.provider import ToolSpec

ASK_TOOL_NAME = "ask_reasoning_model"
# Who the real-time model is in the conversation window: its tier, never the
# provider's name - the provider is an implementation detail behind
# RealtimeProvider (Krzysztof, 2026-12-10).
REALTIME_SPEAKER_LABEL = "Real-time"
# Prefixes the reasoning model's answers inside the real-time session. A
# labelled USER item: Grok takes a system item as background and answers
# "still waiting" instead of relaying it (measured 2026-12-09).
ANSWER_LABEL = "[Od reasoning modelu]"

INSTRUCTIONS = """## Rola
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

# What the tool call returns to the real-time model.
ASK_SENT_NOTE = f"Reasoning model pracuje; odpowiedź przyjdzie jako wiadomość {ANSWER_LABEL}."
ASK_REFUSED_NOTE = "Za dużo pytań w tej minucie - odpowiedz z kontekstu."


def instructions(label: str) -> str:
    return INSTRUCTIONS.format(label=label, tool=ASK_TOOL_NAME, answer_label=ANSWER_LABEL)


# What the reasoning model receives when the real-time model forwards a question.
REASONING_RELAY = (
    "[REAL-TIME MODEL] Krzysztof rozmawia teraz głosowo z real-time modelem, który zna tę rozmowę. "
    "Real-time model przekazuje w jego imieniu: «{question}». Sprawdź w kodzie lub na dysku, jeśli trzeba, "
    "i odpowiedz przez speak: konkretnie, z faktami, do około sześciu zdań. Real-time model przekaże to "
    "Krzysztofowi i będzie z nim o tym dalej rozmawiał."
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
