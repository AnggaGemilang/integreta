"""Judging the outcome of one question: genuinely answered, or not.

The ``escalated`` column on its own is misleading. It is only true when the
guardrail stopped the process BEFORE the LLM was called. The far more common
case is that the LLM runs, finds the context inadequate, and replies "the rule
was not found, please contact HR". That is not an answered question at all,
yet it was recorded as one - so the dashboard reported a success rate higher
than reality.

This module separates the two, plus a third state that was equally hidden:
an answer that could not be composed at all.
"""

from enum import Enum

# Imported rather than restated so the judgement here can never drift from the
# sentence actually sent to the user.
from app.core.domain.messages import FALLBACK_ANSWER
from app.core.domain.whatsapp_format import SOURCE_MARKER


class Outcome(str, Enum):
    #: Answered from the documents.
    ANSWERED = "answered"
    #: The guardrail stopped before the LLM - no chunk was close enough.
    ESCALATED = "escalated"
    #: The LLM answered, but said the basis is not in the documents.
    NO_BASIS = "no_basis"
    #: No answer could be composed (repeated empty replies, or time ran out).
    FAILED = "failed"


# Signs that the model declared it had no basis. This list cannot be complete -
# free models are not consistent in their wording - so the judgement is an
# estimate, and it carries its own name so it is never confused with
# ``escalated``, which is certain.
_NO_BASIS_PHRASES = (
    "tidak ditemukan",
    "belum ditemukan",
    "tidak menemukan",
    "tidak diatur",
    "belum diatur",
    "tidak tercantum",
    "tidak tersedia di dokumen",
)


def classify(answer: str | None, *, escalated: bool) -> Outcome:
    """Work out the outcome of one question.

    Order matters: the CERTAIN states are decided first, the estimated one
    last.

    The presence of a "Sumber:" line is taken as proof the model did find a
    basis - a sentence such as "the rounding rule was not found" inside an
    otherwise cited answer does not make the question unanswered.
    """
    if escalated:
        return Outcome.ESCALATED

    text = (answer or "").strip()
    if not text:
        return Outcome.FAILED
    if text == FALLBACK_ANSWER.strip():
        return Outcome.FAILED

    lowered = text.lower()
    if SOURCE_MARKER.lower() in lowered:
        return Outcome.ANSWERED
    if any(phrase in lowered for phrase in _NO_BASIS_PHRASES):
        return Outcome.NO_BASIS
    return Outcome.ANSWERED
