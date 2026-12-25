"""Grading a participant's free-text answer: classifying it, and writing feedback.

Deliberately kept out of the lesson engine. The engine is pure and never
touches the network, so the whole lesson flow can be tested without an LLM;
here - and only here - a free-text answer meets the model.

Two decisions shape this module:

- A failure NEVER stops the participant. Failed grading falls back to the
  default class, failed feedback falls back to the text in the content file. A
  lesson that stalls because the model is having a bad day is far worse than
  feedback that is less personal.
- The prompt never reaches the participant. It carries the full grading rubric
  including a model answer - leak it once and the exercise is worthless.
"""

import logging

from app.core.domain.lesson import Classify, GeneratedMessage, TextMessage
from app.core.domain.lesson_content import ANSWER_PLACEHOLDER
from app.core.domain.outgoing_text import DEFAULT_RULES, FormatRules, finalize
from app.core.port import LanguageModel

logger = logging.getLogger(__name__)

# The class labels are short, but the token budget must NOT be trimmed to their
# length. max_tokens covers reasoning tokens too, and free reasoning models
# spend their budget thinking first - a budget of 20 made the reply empty EVERY
# time, so every answer silently fell back to the default class (measured
# 25 Dec 2026). The budget is therefore the reasoning allowance plus enough
# room to write one label.
_ROOM_FOR_LABEL = 50


class LessonGrader:
    def __init__(
        self,
        *,
        llm: LanguageModel,
        rules: FormatRules = DEFAULT_RULES,
        reasoning_budget: int = 1500,
    ) -> None:
        self._llm = llm
        self._rules = rules
        self._reasoning_budget = reasoning_budget

    def classify_answer(self, answer: str, rule: Classify) -> str:
        """Decide which class this free-text answer belongs to.

        Returns a class key. If the model fails, replies outside the list, or
        returns anything unrecognised, ``rule.default`` is used."""
        options = "\n".join(
            f"- {key}: {description}" for key, description in rule.classes.items()
        )
        # The instructions are in Indonesian because the answers being graded
        # are, and mixing languages measurably confused the smaller models.
        messages = [
            {
                "role": "system",
                "content": (
                    "Kamu pengelompok jawaban latihan. Jawab HANYA dengan satu kunci "
                    "kelas dari daftar, tanpa tanda baca, tanpa penjelasan.\n\n"
                    f"Kelas yang tersedia:\n{options}"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{rule.context}\n\n"
                    f"Jawaban peserta:\n{answer}\n\n"
                    "Kunci kelasnya:"
                ),
            },
        ]

        try:
            reply = self._llm.complete(messages, max_tokens=self._label_budget())
        except Exception:
            logger.warning(
                "Grading failed, using default class '%s'", rule.default, exc_info=True
            )
            return rule.default

        chosen = _match_label(reply, rule)
        if chosen is None:
            logger.warning(
                "Unrecognised class from the model | reply=%r | default=%s",
                reply, rule.default,
            )
            return rule.default
        logger.info("Free-text answer graded | answer_class=%s", chosen)
        return chosen

    def feedback(self, message: GeneratedMessage, answer: str) -> TextMessage:
        """Write feedback on the participant's answer.

        The result is always a text message ready to send - if the model fails,
        the fallback text from the content file is used instead."""
        prompt = message.prompt.replace(ANSWER_PLACEHOLDER, answer)

        try:
            written = self._llm.complete([{"role": "user", "content": prompt}])
        except Exception:
            logger.warning("Writing feedback failed, using the fallback text", exc_info=True)
            written = None

        if not written or not written.strip():
            logger.warning("Empty feedback from the model, using the fallback text")
            return TextMessage(text=finalize(message.fallback, self._rules))

        return TextMessage(text=finalize(written, self._rules) or message.fallback)

    def _label_budget(self) -> int:
        return self._reasoning_budget + _ROOM_FOR_LABEL


def _match_label(reply: str | None, rule: Classify) -> str | None:
    """Accept a reply that is not an exact match.

    Small models often add punctuation or quotes, or write the key inside a
    sentence. Rejecting all of that would fall back to the default when the
    answer was in fact correct."""
    if not reply:
        return None
    cleaned = reply.strip().strip("\"'`.").lower()
    for key in rule.classes:
        if cleaned == key.lower():
            return key
    for key in rule.classes:
        if key.lower() in cleaned:
            return key
    return None
