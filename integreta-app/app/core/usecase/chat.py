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
from app.core.domain.agent import AgentRef
from app.core.domain.keyword_router import Intent, route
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
from app.core.port import AgentCatalog, ConversationLog, EmployeeDirectory, HrSessionLog, SessionStore
from app.core.usecase.lesson import (
    LESSON_PAUSED_HINT,
    RESUME_LESSON_HINT,
    VOICE_DURING_LESSON_MESSAGE,
    LessonUseCase,
)
from app.core.domain.hr_prompt import PromptOptions
from app.core.usecase.rag import RagSettings, RagUseCase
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
        agents: AgentCatalog,
        rag: RagUseCase,
        voice: VoiceNoteUseCase,
        rules: FormatRules = DEFAULT_RULES,
        test_numbers: Collection[str] = (),
        company_name: str = "perusahaan",
    ) -> None:
        self._sessions = sessions
        self._employees = employees
        self._hr_log = hr_log
        self._conversations = conversations
        self._lesson = lesson
        self._agents = agents
        self._rag = rag
        self._voice = voice
        self._rules = rules
        self._test_numbers = test_numbers
        self._company_name = company_name

    # -------------------------------------------------------------- entry point

    def handle_incoming_message(
        self,
        session_id: str,
        text: str,
        voice_media_url: str | None = None,
    ) -> ChatAskResponse:
        """The order: nobody in a flow -> greet (and check the number is
        registered), and this message is NOT answered as a question. Already in
        a flow -> hand the message to that agent, unless it is some agent's
        trigger or a session keyword."""
        active, attempt = self._active(session_id)

        # Voice notes are transcribed here rather than in the caller, so the
        # WhatsApp path and /chat/ask keep a single way in.
        if voice_media_url:
            return self._handle_voice(session_id, voice_media_url, active)

        routing = route(
            text,
            active=active,
            registry=self._agents.registry(),
            has_pending_transcript=self._sessions.get_pending_transcript(session_id) is not None,
        )

        if routing.intent is Intent.NOTHING_TO_SUBMIT:
            return self._text_response(NOTHING_TO_SUBMIT_MESSAGE)

        if routing.intent is Intent.SUBMIT_TRANSCRIPT:
            submitted = self._sessions.pop_pending_transcript(session_id)
            logger.info("Transcript confirmed by the user | session=%s", session_id)
            return self._answer(session_id, submitted or "", active)

        # An ordinary text message cancels a transcript left hanging - the user
        # has clearly chosen to type it again rather than send what we heard.
        self._sessions.clear_pending_transcript(session_id)

        if routing.intent is Intent.END_SESSION:
            return self._end_session(session_id)

        if routing.intent is Intent.START_AGENT:
            return self.start_agent(session_id, routing.agent)

        if routing.intent is Intent.AGENT_INPUT and active.kind == "script":
            return self._lesson.answer(session_id, attempt, text)

        if routing.intent is Intent.NO_SESSION_HINT:
            # A greeting that doubles as the registered-number check. The
            # triggering message itself is not answered as a question.
            return self._greet(session_id)

        return self._answer(session_id, text, active)

    def start_agent(self, session_id: str, agent) -> ChatAskResponse:
        """Start one agent for one number.

        Public because this is also how a broadcast begins a flow: blasting an
        agent is the same act as the participant typing its trigger, so it goes
        through this one door rather than a second implementation that would
        be free to gate differently."""
        if not self._employees.is_registered(session_id):
            logger.warning(
                "Unregistered number tried to start an agent | session=%s", session_id
            )
            return ChatAskResponse(
                reply=finalize(NOT_REGISTERED_MESSAGE, self._rules), status="not_registered"
            )

        # Whatever was open is closed first, so the next message is not routed
        # to the flow the participant has just left.
        self._sessions.delete_session(session_id)
        self._hr_log.end_hr_session(session_id, "agent")

        if agent.kind == "script":
            return self._lesson.start(
                session_id,
                self._agents.lesson_for(agent),
                agent_id=agent.agent_id,
                agent_version=agent.version,
            )
        return self._start_rag(session_id, agent)

    # ------------------------------------------------------------ where they are

    def _active(self, session_id: str) -> tuple[AgentRef | None, dict | None]:
        """Which agent this participant is currently inside.

        Inferred from state that already exists rather than from a marker of
        its own, which would be a third source of truth free to fall out of
        step with the other two.

        A rag session wins over a script attempt, and that ordering IS the
        suspend-and-resume rule: someone who interrupts a lesson with TANYA HR
        really is asking a question, and their lesson waits durably in Postgres
        until that session closes. Removing the precedence would not simplify
        anything - it would delete the feature."""
        slug = self._sessions.active_agent(session_id)
        if slug:
            ref = self._agents.by_slug(slug)
            if ref is not None:
                return ref, None
        attempt = self._lesson.open_attempt(session_id)
        if attempt:
            # lesson_id has always held what is now the agent slug, so attempts
            # started before agents existed still resolve.
            return self._agents.by_slug(attempt["lesson_id"]), attempt
        return None, None

    # ------------------------------------------------------------------ actions

    def _end_session(self, session_id: str) -> ChatAskResponse:
        self._sessions.delete_session(session_id)
        self._hr_log.end_hr_session(session_id, "user")
        logger.info("Session closed at the user's request | session=%s", session_id)
        message = SESSION_END_MESSAGE
        if self._lesson.open_attempt(session_id):
            # Without this reminder, a participant who interrupted their lesson
            # has no clue that it is still waiting for an answer.
            message = f"{SESSION_END_MESSAGE}\n\n{RESUME_LESSON_HINT}"
        return ChatAskResponse(reply=finalize(message, self._rules), status="session_ended")

    def _start_rag(self, session_id: str, agent: AgentRef) -> ChatAskResponse:
        """Open a question-and-answer session with a rag agent.

        The triggering message itself is NOT answered as a question - it only
        opens the session, exactly as the first contact always did."""
        config = self._agents.rag_config_for(agent)
        greeting = config.greeting if config else WELCOME_MESSAGE

        self._sessions.start_session(session_id, agent.slug)
        # The session is recorded in ONE place, right here - the same point
        # where the Redis session is born. Recording it anywhere else would
        # create two sources of truth free to disagree on the count.
        self._hr_log.start_hr_session(
            session_id,
            self._employees.employee_id_for(session_id),
            is_test_number(session_id, self._test_numbers),
        )
        logger.info("Agent started | sender=%s | agent=%s", session_id, agent.slug)

        reply = finalize(greeting, self._rules)
        if self._lesson.open_attempt(session_id):
            reply = finalize(f"{greeting}\n\n{LESSON_PAUSED_HINT}", self._rules)
        return ChatAskResponse(reply=reply, status="greeted")

    def _greet(self, session_id: str) -> ChatAskResponse:
        """A message that matches no trigger, from someone in no flow.

        Doubles as the registered-number check. When the tenant names a default
        agent this opens it, which is how today's behaviour is preserved: the
        first message has always opened Tanya HR without being answered as a
        question. With no default, the participant is told what is available
        rather than dropped into something."""
        if not self._employees.is_registered(session_id):
            logger.warning("First contact | sender=%s | NOT registered", session_id)
            return ChatAskResponse(
                reply=finalize(NOT_REGISTERED_MESSAGE, self._rules), status="not_registered"
            )

        default = self._agents.default_agent()
        if default is not None and default.kind == "rag":
            return self._start_rag(session_id, default)
        if default is not None:
            return self.start_agent(session_id, default)

        return ChatAskResponse(
            reply=finalize(self._menu(), self._rules), status="greeted"
        )

    def _menu(self) -> str:
        """The greeting when no default agent is set: what can be typed.

        Built from the registry rather than written down, so an agent created
        this morning appears here without anyone remembering to add it."""
        agents = sorted(
            self._agents.registry().by_trigger.values(), key=lambda a: (a.day or 99, a.slug)
        )
        if not agents:
            return WELCOME_MESSAGE
        lines = "\n".join(f"- *{a.trigger}* : {a.name}" for a in agents)
        return f"{WELCOME_MESSAGE}\n\nKetik salah satu ini:\n{lines}"

    def _answer(self, session_id: str, question: str, agent: AgentRef | None = None) -> ChatAskResponse:
        result = self.ask(session_id=session_id, question=question, agent=agent)
        return ChatAskResponse(
            reply=finalize(result.answer, self._rules, with_closing=True),
            status="answered",
            escalated=result.escalated,
            top_similarity=result.top_similarity,
            matched_chunks=result.matched_chunks,
            usage=result.usage,
        )

    def _handle_voice(
        self, session_id: str, media_url: str, active: AgentRef | None
    ) -> ChatAskResponse:
        """Transcribe a voice note, then ask for confirmation before acting.

        With no agent active, the voice note is NOT transcribed at all - a
        first message only triggers the greeting, and transcribing there would
        burn quota on a result thrown away immediately."""
        if active is None:
            return self._greet(session_id)

        if active.kind == "script":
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

    def ask(
        self, session_id: str, question: str, agent: AgentRef | None = None
    ) -> RagAnswer:
        """The one way into question answering, used by /chat/ask as well."""
        logger.info("Processing question | session=%s", session_id)
        logger.debug("Question body | session=%s | question=%r", session_id, question)

        history = self._history(session_id)
        logger.debug("Session history read | session=%s | turns=%d", session_id, len(history))

        settings, prompt = self._rag_profile(agent)
        result = self._rag.answer_question(question, history, settings, prompt)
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

    def _rag_profile(self, agent: AgentRef | None) -> tuple[RagSettings | None, PromptOptions | None]:
        """Turn the active agent's config into what one answer needs.

        None for both means "use what the container was built with", which is
        what happens when no agent could be resolved - a session written before
        agents existed, say. Falling back to the tenant defaults keeps that
        person answered rather than silently broken."""
        if agent is None or agent.kind != "rag":
            return None, None
        config = self._agents.rag_config_for(agent)
        if config is None:
            return None, None

        documents = self._agents.document_ids_for(agent)
        settings = RagSettings(
            top_k=config.top_k,
            relevance_threshold=config.relevance_threshold,
            document_ids=tuple(documents),
        )
        prompt = PromptOptions(
            perusahaan=self._company_name,
            structure_enabled=config.structure_enabled,
            bold_char=self._rules.bold_char,
            max_chars=config.max_chars,
            persona=config.persona,
            extra_instructions=config.extra_instructions,
        )
        return settings, prompt

    def _history(self, sender_id: str) -> list[tuple[str, str]]:
        session = self._sessions.get_session(sender_id)
        return [(turn.role, turn.text) for turn in session.history]

    def _text_response(self, message: str) -> ChatAskResponse:
        return ChatAskResponse(reply=finalize(message, self._rules), status="answered")
