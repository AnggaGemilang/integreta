"""Keyword recognition and routing for incoming messages.

In the Botpress system this logic lived in two places: the Cloudflare Worker
(``COMMANDS``, the session gate) and the Raw Input validator inside the bot.
The two drifted apart - ``SIMPAN`` was dropped by the Worker at one point, so
the user got no reply at all.

Here they are one pure function, so there is a single source of truth, it can
be tested without WhatsApp, and the webhook path and the ``/chat/ask`` path
cannot behave differently.
"""

import re
from enum import Enum

_WHITESPACE = re.compile(r"\s+")


class Command(str, Enum):
    """The keywords the system recognises. The words themselves are the ones
    employees type, so they stay in Indonesian."""

    MULAI = "MULAI"
    LANJUT = "LANJUT"
    A = "A"
    B = "B"
    C = "C"
    SIMPAN = "SIMPAN"
    SUDAH = "SUDAH"
    ADAPTIF = "ADAPTIF"
    TANYA_HR = "TANYA HR"
    #: Sends the voice-note transcript currently held back. Handled at bot
    #: level rather than in the Worker, which is why it never appeared in the
    #: Worker's ``COMMANDS``.
    KIRIM = "KIRIM"
    #: Added to the Worker on 21 Dec 2026. Its purpose was never traced -
    #: see KONFIRMASI.md item C4.
    SATU = "1"


class SessionMode(str, Enum):
    """Which kind of session a number is currently in."""

    NONE = "none"
    HR = "hr"
    LESSON = "lesson"
    ADAPTIVE = "adaptive"


class Intent(str, Enum):
    """The routing result: what should be done with this message."""

    START_LESSON = "start_lesson"
    START_ADAPTIVE = "start_adaptive"
    START_HR = "start_hr"
    LESSON_STEP = "lesson_step"
    ADAPTIVE_ANSWER = "adaptive_answer"
    HR_QUESTION = "hr_question"
    END_HR = "end_hr"
    SUBMIT_TRANSCRIPT = "submit_transcript"
    NOTHING_TO_SUBMIT = "nothing_to_submit"
    NO_SESSION_HINT = "no_session_hint"
    IGNORE = "ignore"


def normalize(text: str) -> str:
    """The canonical form used for keyword matching.

    Outer whitespace is dropped, inner runs are collapsed to one space, then the
    text is upper-cased. That makes ``" tanya   hr "`` equal to ``"TANYA HR"``.
    """
    return _WHITESPACE.sub(" ", text.strip()).upper()


def classify(text: str) -> Command | None:
    """Recognise the keyword in one incoming message.

    Matching is on the **whole message**, never a substring. ``"A"`` is a
    multiple-choice answer, but ``"Aku mau tanya"`` is not. This follows the
    Botpress validator ``input.trim().toUpperCase() === 'LANJUT'``.

    :returns: a ``Command`` on a match, ``None`` for an ordinary message.
    """
    if not text:
        return None
    try:
        return Command(normalize(text))
    except ValueError:
        return None


def route(
    text: str,
    mode: SessionMode,
    *,
    has_pending_transcript: bool = False,
) -> Intent:
    """Decide what to do with one incoming message.

    This decision table reproduces the Botpress Worker's behaviour. Two things
    are worth keeping:

    - A message that **starts** a session is not also processed as session
      content. ``TANYA HR`` is answered with a greeting, not treated as a RAG
      question.
    - Outside a session, an unrecognised message gets a hint rather than
      silence. Going silent on the user is a real defect that once happened
      with ``SIMPAN``.

    :param has_pending_transcript: a voice-note transcript is being held back
        awaiting confirmation. Only then does ``KIRIM`` carry special meaning;
        otherwise it is ordinary text.
    """
    command = classify(text)

    if command is Command.KIRIM and mode is not SessionMode.NONE:
        # KIRIM with nothing held back is not a question. Passing it to RAG
        # makes the bot answer "not found in the documents" to a command word,
        # and burns an embedding call for nothing.
        return Intent.SUBMIT_TRANSCRIPT if has_pending_transcript else Intent.NOTHING_TO_SUBMIT

    if mode is SessionMode.NONE:
        if command is Command.MULAI:
            return Intent.START_LESSON
        if command is Command.ADAPTIF:
            return Intent.START_ADAPTIVE
        if command is Command.TANYA_HR:
            return Intent.START_HR
        return Intent.NO_SESSION_HINT

    if mode is SessionMode.HR:
        if command is Command.SUDAH:
            return Intent.END_HR
        # MULAI during an HR session is a request to switch to the lesson, not
        # a question. Without this, a participant who forgot to type SUDAH gets
        # a RAG answer about the word "MULAI" and the lesson never starts.
        if command is Command.MULAI:
            return Intent.START_LESSON
        return Intent.HR_QUESTION

    if mode is SessionMode.LESSON:
        if command is Command.MULAI:
            return Intent.START_LESSON
        # Interrupting the lesson to ask HR something. Lesson progress is
        # stored durably, so it resumes once the HR session closes.
        if command is Command.TANYA_HR:
            return Intent.START_HR
        if command is Command.ADAPTIF:
            return Intent.START_ADAPTIVE
        # Everything else goes to the lesson engine, NOT filtered here. The
        # list of valid answers lives in the lesson definition, and only the
        # engine knows what this step is waiting for - A/B, a keyword, or free
        # text. Filtering here would silently discard the free-text answers of
        # Lesson 2, and a wrong answer would never trigger a retry message.
        return Intent.LESSON_STEP

    if mode is SessionMode.ADAPTIVE:
        if command is Command.ADAPTIF:
            return Intent.START_ADAPTIVE
        if command is Command.LANJUT:
            return Intent.LESSON_STEP
        return Intent.ADAPTIVE_ANSWER

    raise ValueError(f"Unknown SessionMode: {mode!r}")
