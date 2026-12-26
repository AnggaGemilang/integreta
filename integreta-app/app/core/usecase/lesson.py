"""Running a lesson for one participant: engine + storage + reply text.

The division of labour is deliberately sharp:

- ``domain.lesson_engine``    pure; knows nothing of a database or WhatsApp
- ``port.LessonAttemptStore`` only knows how to store; knows no lesson rules
- this class                  joins the two and shapes the reply

That is what lets the engine and the content be tested without Postgres, and
keeps lesson rules from leaking into SQL.
"""

import logging
from collections.abc import Collection

from app.core.domain import lesson_engine
from app.core.domain.chat import ChatAskResponse
from app.core.domain.lesson import GeneratedMessage, Lesson, Message, OutgoingMessage, TextMessage
from app.core.domain.outgoing_text import DEFAULT_RULES, FormatRules, finalize
from app.core.domain.test_mode import is_test_number
from app.core.port import AgentCatalog, EmployeeDirectory, LessonAttemptStore
from app.core.usecase.lesson_grading import LessonGrader

logger = logging.getLogger(__name__)

# Wording stays in Indonesian: participants read these on WhatsApp.
LESSON_NOT_AVAILABLE_MESSAGE = (
    "Materi pelajarannya belum tersedia. Silakan hubungi tim HR ya."
)

LESSON_CHANGED_MESSAGE = (
    "Maaf, materi pelajarannya baru saja diperbarui sehingga posisi terakhirmu "
    "tidak bisa dilanjutkan. Ketik *MULAI* untuk mengulang dari awal."
)

VOICE_DURING_LESSON_MESSAGE = (
    "Selama pelajaran berlangsung, jawabannya diketik ya, bukan pesan suara."
)

RESUME_LESSON_HINT = (
    "Pelajaranmu masih tersimpan. Balas pertanyaan terakhir untuk melanjutkan, "
    "atau ketik *MULAI* untuk mengulang dari awal."
)

LESSON_PAUSED_HINT = (
    "Pelajaranmu dijeda dulu dan tidak hilang. Ketik *SUDAH* kalau pertanyaanmu "
    "sudah terjawab, nanti pelajarannya bisa dilanjutkan."
)


class LessonUseCase:
    def __init__(
        self,
        *,
        attempts: LessonAttemptStore,
        employees: EmployeeDirectory,
        catalog: AgentCatalog,
        grader: LessonGrader,
        rules: FormatRules = DEFAULT_RULES,
        test_numbers: Collection[str] = (),
    ) -> None:
        self._attempts = attempts
        self._employees = employees
        self._catalog = catalog
        self._grader = grader
        self._rules = rules
        self._test_numbers = test_numbers

    # ------------------------------------------------------------------ flow

    def open_attempt(self, whatsapp: str) -> dict | None:
        """The lesson this number is in the middle of, if any."""
        return self._attempts.get_open_attempt(whatsapp)

    def start(
        self,
        whatsapp: str,
        lesson: Lesson | None,
        agent_id: int | None = None,
        agent_version: int | None = None,
    ) -> ChatAskResponse:
        """Start this flow for this participant.

        Takes the Lesson rather than the trigger that selected it: the router
        has already matched the trigger to an agent, and resolving it a second
        time here would be two lookups that can disagree.

        agent_id/agent_version are pinned onto the attempt, so the participant
        finishes on the version they started even if an admin publishes a new
        one mid-way. They are optional only for tests that drive the engine
        directly.

        Starts over if the participant has begun it before - the store marks
        the earlier attempt 'abandoned', so the history stays in the report."""
        if lesson is None:
            logger.warning("Agent has no published flow | agent_id=%s", agent_id)
            return self._text_response(LESSON_NOT_AVAILABLE_MESSAGE)

        try:
            result = lesson_engine.start(lesson)
        except lesson_engine.LessonEngineError:
            logger.exception("Lesson %s failed to start", lesson.lesson_id)
            return self._text_response(LESSON_CHANGED_MESSAGE)

        if result.next_step is None:
            # A lesson with no questions at all: send it and track nothing. No
            # attempt row is created, because the table requires a running
            # attempt to have a position.
            logger.warning("Lesson %s finished without asking anything", lesson.lesson_id)
            return self._response(result.messages, "lesson_completed")

        attempt = self._attempts.start_attempt(
            whatsapp=whatsapp,
            lesson_id=lesson.lesson_id,
            first_step=result.next_step,
            employee_id=self._employees.employee_id_for(whatsapp),
            day=lesson.day,
            is_test=is_test_number(whatsapp, self._test_numbers),
            agent_id=agent_id,
            agent_version=agent_version,
        )
        logger.info(
            "Lesson started | number=%s | lesson=%s | attempt=%s",
            whatsapp, lesson.lesson_id, attempt["attempt_id"],
        )
        return self._response(result.messages, "lesson_started")

    def answer(self, whatsapp: str, attempt: dict, reply: str) -> ChatAskResponse:
        """Process one participant reply in a lesson already under way.

        The flow is read at the version pinned on the attempt, not at whatever
        is published now. That is what lets an admin edit a live flow without
        detonating everyone standing inside it: the step this participant is
        waiting on is guaranteed to still exist, because the version holding it
        can never be rewritten."""
        lesson = self._catalog.lesson_at(attempt["agent_id"], attempt["agent_version"])
        if lesson is None:
            logger.error(
                "Attempt %s points at agent %s version %s, which cannot be loaded",
                attempt["attempt_id"], attempt.get("agent_id"), attempt.get("agent_version"),
            )
            return self._text_response(LESSON_CHANGED_MESSAGE)

        try:
            result = lesson_engine.answer(
                lesson,
                attempt["current_step"],
                reply,
                attempt.get("answers") or {},
                attempt.get("retry_count") or 0,
                answer_class=self._answer_class(lesson, attempt["current_step"], reply),
            )
        except lesson_engine.LessonEngineError:
            # Usually because the content changed while an attempt was running -
            # the step it was waiting on no longer exists.
            logger.exception("Lesson engine failed | attempt=%s", attempt["attempt_id"])
            return self._text_response(LESSON_CHANGED_MESSAGE)

        if result.finished:
            self._attempts.complete_attempt(attempt["attempt_id"], result.answers)
            return self._response(result.messages, "lesson_completed", answer=reply)

        self._attempts.save_progress(
            attempt["attempt_id"],
            result.next_step,
            result.answers,
            result.retry_count,
        )
        return self._response(result.messages, "lesson_step", answer=reply)

    # --------------------------------------------------------------- grading

    def _answer_class(self, lesson: Lesson, current_step: str, reply: str) -> str | None:
        """Grade a free-text reply into a class, if this step asks for it.

        Skipped for filler that is plainly not an attempt ("ok", "gatau"): the
        engine will ask the participant to try again, and grading such input
        only burns quota on a foregone conclusion."""
        step = lesson.step_map().get(current_step)
        if not (step and step.expect and step.expect.classify):
            return None
        if not lesson_engine.is_meaningful(reply):
            return None
        return self._grader.classify_answer(reply, step.expect.classify)

    # ----------------------------------------------------------------- reply

    def _prepare(self, message: Message, answer: str) -> OutgoingMessage:
        """Turn one content message into a message ready to send.

        A `generated` message is written by the LLM here. It must never be sent
        raw: its prompt carries the full grading rubric and a model answer."""
        if isinstance(message, GeneratedMessage):
            return self._grader.feedback(message, answer)
        return self._tidy(message)

    def _tidy(self, message: Message) -> Message:
        """Run lesson text through the same formatting rules as HR answers.

        Content is written by non-technical people, so it cannot be assumed
        tidy. If tidying empties it, the original is kept - slightly messy beats
        sending an empty message."""
        if isinstance(message, TextMessage):
            return message.model_copy(
                update={"text": finalize(message.text, self._rules) or message.text}
            )
        if message.caption:
            return message.model_copy(
                update={"caption": finalize(message.caption, self._rules) or message.caption}
            )
        return message

    def _response(
        self, messages: list[Message], status: str, answer: str = ""
    ) -> ChatAskResponse:
        prepared = [self._prepare(m, answer) for m in messages]
        return ChatAskResponse(
            reply="\n\n".join(t for t in (_text_of(m) for m in prepared) if t),
            messages=prepared,
            status=status,
        )

    def _text_response(self, text: str) -> ChatAskResponse:
        """A system message on the lesson path. Its status is 'answered' rather
        than a lesson status, because no lesson progress happened."""
        return ChatAskResponse(reply=finalize(text, self._rules), status="answered")


def _text_of(message: Message) -> str:
    return getattr(message, "text", None) or getattr(message, "caption", None) or ""
