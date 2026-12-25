"""Tidying text just before it goes out to the user.

This module used to read configuration directly. The rules now arrive as a
value, which is what keeps the domain pure: no file under ``app/core/domain/``
may know that configuration, an .env file or environment variables exist.
Turning Settings into FormatRules happens once, at startup, in
``app/wiring.py``.

The side effect is good for tests: any rule can be exercised by building a
FormatRules on the spot, with nothing to patch.
"""

from dataclasses import dataclass

from app.core.domain.whatsapp_format import CLOSING_SENTENCE, normalize_whatsapp, truncate


@dataclass(frozen=True)
class FormatRules:
    """How outgoing text is tidied, derived from the RESPONSE_* flags in .env."""

    #: False turns off ALL formatting, not part of it - the length cap still
    #: applies, because that is about sending cost rather than formatting.
    normalization_enabled: bool = True
    closing_enabled: bool = True
    bold_char: str = "*"
    max_chars: int = 0


#: Used when a caller names no rules. These values match the .env defaults, so
#: behaviour never changes quietly.
DEFAULT_RULES = FormatRules()


def finalize(text: str, rules: FormatRules = DEFAULT_RULES, *, with_closing: bool = False) -> str:
    """Tidy text just before it is sent to the user.

    with_closing applies ONLY to answers inside a question-and-answer session.
    System messages - the greeting, "number not registered", the sign-off - must
    not end with an invitation to ask again."""
    if not rules.normalization_enabled:
        return truncate(text, rules.max_chars)

    closing = CLOSING_SENTENCE if (with_closing and rules.closing_enabled) else None
    return normalize_whatsapp(
        text,
        bold_char=rules.bold_char,
        closing=closing,
        max_chars=rules.max_chars,
    )
