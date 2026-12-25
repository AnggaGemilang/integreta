"""One way in for EVERY incoming message.

Used by the WhatsApp path (webhook and worker) and by the /chat/ask endpoint
alike, so both pass through exactly the same registered-number and session gate
- one path, not two implementations that sooner or later behave differently.

Every reply is run through finalize() here rather than at the point of sending,
so the WhatsApp path and /chat/ask produce identical text.
"""

import logging
from collections.abc import Collection

from app.core.domain.answer_outcome import classify
from app.core.domain.chat import ChatAskResponse, RagAnswer
from app.core.domain.keyword_router import Intent, SessionMode, route
from app.core.domain.messages import (
    NOT_REGISTERED_MESSAGE,
    NOTHING_TO_SUBMIT_MESSAGE,
    SESSION_END_MESSAGE,
    VOICE_FAILED_MESSAGE,
    WELCOME_MESSAGE,
    voice_confirmation_message,
)
from app.core.domain.outgoing_text import DEFAULT_RULES, FormatRules, finalize
from app.core.domain.test_mode import is_test_number
from app.core.port import ConversationLog, EmployeeDirectory, HrSessionLog, SessionStore
from app.core.usecase.lesson import (
    LESSON_PAUSED_HINT,
    RESUME_LESSON_HINT,
    VOICE_DURING_LESSON_MESSAGE,
    LessonUseCase,
)
from app.core.usecase.rag import RagUseCase
from app.core.usecase.voice_note import VoiceNoteError, VoiceNoteUseCase

logger = logging.getLogger(__name__)


class ChatUseCase:
    def __init__(
        self,
        *,
        sessions: SessionStore,
        employees: EmployeeDirectory,
        hr_log: HrSessionLog,
        conversations: ConversationLog,
        lesson: LessonUseCase,
        rag: RagUseCase,
        voice: VoiceNoteUseCase,
        rules: FormatRules = DEFAULT_RULES,
        test_numbers: Collection[str] = (),
    ) -> None:
        self._sessions = sessions
        self._employees = employees
        self._hr_log = hr_log
        self._conversations = conversations
        self._lesson = lesson
        self._rag = rag
        self._voice = voice
        self._rules = rules
        self._test_numbers = test_numbers

    # -------------------------------------------------------------- entry point

    def handle_incoming_message(
        self,
        session_id: str,
        text: str,
        voice_media_url: str | None = None,
    ) -> ChatAskResponse:
        """The order: no active session -> greet (and check the number is
        registered), and this message is NOT answered as a question. Session
        already active -> run RAG, unless the message is a keyword with a
        meaning of its own."""
        mode, attempt = self._mode(session_id)

        # Voice notes are transcribed here rather than in the caller, so the
        # WhatsApp path and /chat/ask keep a single way in.
        if voice_media_url:
            return self._handle_voice(session_id, voice_media_url, mode)

        intent = route(
            text,
            mode,
            has_pending_transcript=self._sessions.get_pending_transcript(session_id) is not None,
        )

        if intent is Intent.NOTHING_TO_SUBMIT:
            return self._text_response(NOTHING_TO_SUBMIT_MESSAGE)

        if intent is Intent.SUBMIT_TRANSCRIPT:
            submitted = self._sessions.pop_pending_transcript(session_id)
            logger.info("Transcript confirmed by the user | session=%s", session_id)
            return self._answer(session_id, submitted or "")

        # An ordinary text message cancels a transcript left hanging - the user
        # has clearly chosen to type it again rather than send what we heard.
        self._sessions.clear_pending_transcript(session_id)

        if intent is Intent.END_HR:
            return self._end_hr(session_id)

        # ADAPTIF and MULAI take the same path: both start a lesson, and the
        # only difference is the trigger word - which is written in the content
        # file, not here. Adding a lesson means adding one content file, not
        # touching the router.
        if intent in (Intent.START_LESSON, Intent.START_ADAPTIVE):
            return self._start_lesson(session_id, text)

        if intent is Intent.LESSON_STEP:
            return self._lesson.answer(session_id, attempt, text)

        if mode is not SessionMode.HR:
            # START_HR and NO_SESSION_HINT both land here: a greeting that
            # doubles as the registered-number check. The triggering message
            # itself is not answered as a question.
            return self._greet(session_id, paused=mode is SessionMode.LESSON)

        return self._answer(session_id, text)

    # --------------------------------------------------------------------- mode

    def _mode(self, session_id: str) -> tuple[SessionMode, dict | None]:
        """Work out where this participant currently is.

        No separate mode marker is stored: the mode is INFERRED from state that
        already exists. A marker of its own would be a third source of truth,
        free to fall out of step with the other two.

        An HR session wins over a lesson. A participant who interrupts with
        TANYA HR really is asking a question; their lesson is stored durably in
        Postgres and waits until the HR session closes."""
        if self._sessions.session_exists(session_id):
            return SessionMode.HR, None
        attempt = self._lesson.open_attempt(session_id)
        if attempt:
            return SessionMode.LESSON, attempt
        return SessionMode.NONE, None

    # ------------------------------------------------------------------ actions

    def _end_hr(self, session_id: str) -> ChatAskResponse:
        self._sessions.delete_session(session_id)
        self._hr_log.end_hr_session(session_id, "user")
        logger.info("Session closed at the user's request | session=%s", session_id)
        message = SESSION_END_MESSAGE
        if self._lesson.open_attempt(session_id):
            # Without this reminder, a participant who interrupted their lesson
            # has no clue that it is still waiting for an answer.
            message = f"{SESSION_END_MESSAGE}\n\n{RESUME_LESSON_HINT}"
        return ChatAskResponse(reply=finalize(message, self._rules), status="session_ended")

    def _start_lesson(self, session_id: str, text: str) -> ChatAskResponse:
        """Start a lesson. The registered-number gate applies exactly as it does
        for Tanya HR."""
        if not self._employees.is_registered(session_id):
            logger.warning(
                "Unregistered number tried to start a lesson | session=%s", session_id
            )
            return ChatAskResponse(
                reply=finalize(NOT_REGISTERED_MESSAGE, self._rules), status="not_registered"
            )
        # The HR session is closed so the mode does not stay HR on the next
        # message - if it did, the participant's A/B answers would be sent to
        # RAG as questions and the lesson would never move.
        self._sessions.delete_session(session_id)
        self._hr_log.end_hr_session(session_id, "lesson")
        return self._lesson.start(session_id, text)

    def _greet(self, session_id: str, paused: bool = False) -> ChatAskResponse:
        greeting, registered = self._first_contact(session_id)
        if registered and paused:
            greeting = f"{greeting}\n\n{LESSON_PAUSED_HINT}"
        return ChatAskResponse(
            reply=finalize(greeting, self._rules),
            status="greeted" if registered else "not_registered",
        )

    def _first_contact(self, sender_id: str) -> tuple[str, bool]:
        """Called when there is no active session for this sender (first ever
        contact, or the previous session expired). The user's message at this
        point is NOT processed as a RAG question - it only triggers the
        registered-number check and the greeting."""
        if self._employees.is_registered(sender_id):
            self._sessions.start_session(sender_id)
            # The session is recorded in ONE place, right here - the same point
            # where the Redis session is born. Recording it anywhere else would
            # create two sources of truth free to disagree on the count.
            self._hr_log.start_hr_session(
                sender_id,
                self._employees.employee_id_for(sender_id),
                is_test_number(sender_id, self._test_numbers),
            )
            logger.info(
                "First contact | sender=%s | registered, new session started", sender_id
            )
            return WELCOME_MESSAGE, True
        logger.warning("First contact | sender=%s | NOT registered", sender_id)
        return NOT_REGISTERED_MESSAGE, False

    def _answer(self, session_id: str, question: str) -> ChatAskResponse:
        result = self.ask(session_id=session_id, question=question)
        return ChatAskResponse(
            reply=finalize(result.answer, self._rules, with_closing=True),
            status="answered",
            escalated=result.escalated,
            top_similarity=result.top_similarity,
            matched_chunks=result.matched_chunks,
            usage=result.usage,
        )

    def _handle_voice(
        self, session_id: str, media_url: str, mode: SessionMode
    ) -> ChatAskResponse:
        """Transcribe a voice note, then ask for confirmation before acting.

        With no session yet, the voice note is NOT transcribed at all - a first
        message only triggers the greeting, and transcribing there would burn
        quota on a result thrown away immediately."""
        if mode is SessionMode.NONE:
            return self._greet(session_id)

        if mode is SessionMode.LESSON:
            # Lesson answers are choices and keywords. Transcribing one would
            # spend quota on a result almost certain not to match.
            return self._text_response(VOICE_DURING_LESSON_MESSAGE)

        try:
            transcript = self._voice.transcribe_url(media_url)
        except VoiceNoteError:
            logger.warning(
                "Voice note could not be processed | session=%s", session_id, exc_info=True
            )
            return self._text_response(VOICE_FAILED_MESSAGE)

        self._sessions.save_pending_transcript(session_id, transcript)
        return self._text_response(voice_confirmation_message(transcript))

    # ------------------------------------------------------------ question path

    def ask(self, session_id: str, question: str) -> RagAnswer:
        """The one way into question answering, used by /chat/ask as well."""
        logger.info("Processing question | session=%s", session_id)
        logger.debug("Question body | session=%s | question=%r", session_id, question)

        history = self._history(session_id)
        logger.debug("Session history read | session=%s | turns=%d", session_id, len(history))

        result = self._rag.answer_question(question, history)
        logger.info(
            "RAG done | session=%s | escalated=%s | top_similarity=%.4f",
            session_id, result.escalated, result.top_similarity,
        )

        self._sessions.append_turn(session_id, question, result.answer)
        logger.debug("Session updated | session=%s", session_id)

        # One UPDATE both raises the question count and hands back the session
        # id, linking this question row to the same session.
        hr_session_id = self._hr_log.record_question(session_id)

        self._conversations.insert_conversation_log(
            sender_id=session_id,
            hr_session_id=hr_session_id,
            # Judged here, in the same place it is recorded, so no log row can
            # slip through without an outcome.
            outcome=classify(result.answer, escalated=result.escalated).value,
            question=question,
            answer=result.answer,
            escalated=result.escalated,
            top_similarity=result.top_similarity,
            matched_chunks=result.matched_chunks,
            usage=result.usage,
        )
        logger.debug("Conversation log stored | session=%s", session_id)

        return result

    def _history(self, sender_id: str) -> list[tuple[str, str]]:
        session = self._sessions.get_session(sender_id)
        return [(turn.role, turn.text) for turn in session.history]

    def _text_response(self, message: str) -> ChatAskResponse:
        return ChatAskResponse(reply=finalize(message, self._rules), status="answered")
