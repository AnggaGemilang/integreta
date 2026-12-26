"""Storage contracts OWNED by the core, not by the adapters implementing them.

This is the inversion that makes the layout a hexagon rather than "the
repository pattern with extra folders": at runtime a use case calls Postgres
through a contract declared here; in the source, it is the Postgres adapter
that imports this file and obeys its shape. The core never imports an adapter.

Everything is a Protocol rather than a base class. Existing adapter modules
therefore inherit nothing - having functions with matching names and shapes is
enough for both Python and the type checker. It also means a stand-in for a
test can be a small object, instead of a running Postgres just to check one
branch.
"""

from collections.abc import Sequence
from typing import Any, Protocol

from app.core.domain.agent import AgentRef, RagConfig
from app.core.domain.chat import LlmUsage, RetrievedChunk, SessionData
from app.core.domain.keyword_router import Registry
from app.core.domain.lesson import Lesson


class SessionStore(Protocol):
    """The question-and-answer session currently in progress.

    It is short-lived and carries a TTL: losing it means the next message
    starts from the greeting again, and nothing breaks permanently. That is why
    it may live in Redis. Anything that must survive - lesson results, session
    records - is stored elsewhere.
    """

    def session_exists(self, sender_id: str) -> bool: ...
    def start_session(self, sender_id: str, agent_slug: str | None = None) -> None: ...
    #: Slug of the rag agent this number is in, read on every message.
    def active_agent(self, sender_id: str) -> str | None: ...
    def get_session(self, sender_id: str) -> SessionData: ...
    def append_turn(self, sender_id: str, user_text: str, bot_text: str) -> None: ...
    def delete_session(self, sender_id: str) -> None: ...
    def list_sessions(self) -> list[dict]: ...

    #: A voice-note transcript held back until the user confirms it.
    def save_pending_transcript(self, sender_id: str, transcript: str) -> None: ...
    def get_pending_transcript(self, sender_id: str) -> str | None: ...
    def pop_pending_transcript(self, sender_id: str) -> str | None: ...
    def clear_pending_transcript(self, sender_id: str) -> None: ...


class EmployeeDirectory(Protocol):
    """The numbers allowed to use this service."""

    def is_registered(self, phone_number: str) -> bool: ...
    def employee_id_for(self, phone_number: str) -> str | None: ...
    def get_registered_number(self, phone_number: str) -> dict | None: ...
    def register_number(self, phone_number: str, **columns: Any) -> dict: ...
    def update_number(self, phone_number: str, changes: dict) -> dict | None: ...
    def list_registered_numbers(
        self, include_inactive: bool = True, limit: int | None = None, offset: int = 0
    ) -> list[dict]: ...
    def count_registered_numbers(self, include_inactive: bool = True) -> int: ...
    def unregister_number(self, phone_number: str) -> bool: ...
    def bulk_upsert(self, rows: list[dict]) -> None: ...


class HrSessionLog(Protocol):
    """The durable trace of an HR session: when it opened, when and why it ended."""

    def start_hr_session(
        self, whatsapp: str, employee_id: str | None = None, is_test: bool = False
    ) -> dict: ...
    def get_open_hr_session(self, whatsapp: str) -> dict | None: ...
    #: Raises the question count AND returns the session id in one call, so a
    #: question row can be linked without a second query.
    def record_question(self, whatsapp: str) -> str | None: ...
    def end_hr_session(self, whatsapp: str, ended_by: str) -> dict | None: ...
    def close_stale_hr_sessions(self, ttl_seconds: int) -> int: ...
    def list_hr_sessions(self, limit: int = 1000) -> list[dict]: ...


class LessonAttemptStore(Protocol):
    """Progress and results of a lesson attempt.

    Durable, not temporary: a participant may continue tomorrow, or after
    interrupting the lesson to ask HR a question."""

    def get_open_attempt(self, whatsapp: str, lesson_id: str | None = None) -> dict | None: ...
    def start_attempt(
        self,
        whatsapp: str,
        lesson_id: str,
        first_step: str,
        employee_id: str | None = None,
        day: int | None = None,
        is_test: bool = False,
        agent_id: int | None = None,
        agent_version: int | None = None,
    ) -> dict: ...
    def save_progress(
        self, attempt_id: str, current_step: str, answers: dict, retry_count: int = 0
    ) -> None: ...
    def complete_attempt(self, attempt_id: str, answers: dict) -> dict | None: ...
    def list_attempts(
        self, lesson_id: str | None = None, include_test: bool = False, limit: int = 50
    ) -> list[dict]: ...


class ConversationLog(Protocol):
    """One row per question, with its outcome and what it cost."""

    def insert_conversation_log(
        self,
        sender_id: str,
        question: str,
        answer: str | None,
        escalated: bool,
        top_similarity: float | None,
        matched_chunks: list[RetrievedChunk],
        usage: LlmUsage | None = None,
        hr_session_id: str | None = None,
        outcome: str | None = None,
    ) -> None: ...
    def list_conversation_logs(
        self, sender_id: str | None, limit: int, offset: int
    ) -> list[dict]: ...
    def count_conversation_logs(self, sender_id: str | None) -> int: ...
    def get_conversation_log(self, log_id: int) -> dict | None: ...


class VectorStore(Protocol):
    """Policy documents with their chunks and embeddings."""

    def insert_document(self, title: str, source_path: str | None, version: str | None) -> int: ...
    def insert_chunks(
        self, document_id: int, chunks: list[str], embeddings: list[list[float]]
    ) -> None: ...
    def list_documents(self) -> list[dict]: ...
    def get_document(self, document_id: int) -> dict | None: ...
    def delete_document(self, document_id: int) -> bool: ...
    def search_similar_chunks(
        self,
        query_embedding: list[float],
        top_k: int,
        document_ids: Sequence[int] = (),
    ) -> list[RetrievedChunk]:
        """Nearest chunks, optionally confined to certain documents.

        An EMPTY document_ids means every document this tenant has - not none.
        A newly created agent has nothing assigned yet, and the useful reading
        of that is "it may answer from anything", not "it may answer from
        nothing"."""
        ...


class ReportQuery(Protocol):
    """Reads that exist only for reporting: already joined with the employee
    name and ordered for a human reader, not for the conversation flow."""

    def hr_sessions_for_export(self, limit: int) -> list[dict]: ...
    def hr_questions_for_export(self, limit: int) -> list[dict]: ...
    def lesson_attempts_for_export(self, limit: int) -> list[dict]: ...


class AgentCatalog(Protocol):
    """Where agent definitions come from.

    Read in two halves, and the split is the whole design. `registry()` runs on
    every incoming message and returns only what routing needs - a handful of
    rows, no config. A config is fetched only once an agent has actually been
    chosen, and may be cached forever because it is keyed by
    (agent_id, version) and published versions are never rewritten. So a newly
    published version is a new key rather than an invalidation, and there is no
    cache to go stale across the API and N worker containers.

    There is deliberately no reload(): with immutable versions it would have
    nothing to do."""

    def registry(self) -> Registry: ...
    #: One enabled agent by its slug, for resolving what a session points at.
    def by_slug(self, slug: str) -> AgentRef | None: ...
    #: The agent that greets a message matching no trigger. None = show a menu.
    def default_agent(self) -> AgentRef | None: ...
    #: The flow a script agent runs, at its current published version.
    def lesson_for(self, ref: AgentRef) -> Lesson | None: ...
    #: The flow an attempt already under way is pinned to. A participant
    #: finishes on the version they started, whatever has been published since.
    def lesson_at(self, agent_id: int, version: int) -> Lesson | None: ...
    def rag_config_for(self, ref: AgentRef) -> RagConfig | None: ...
    #: Documents a rag agent may answer from. Empty = all of them.
    def document_ids_for(self, ref: AgentRef) -> list[int]: ...


__all__ = [
    "ConversationLog",
    "EmployeeDirectory",
    "HrSessionLog",
    "LessonAttemptStore",
    "AgentCatalog",
    "ReportQuery",
    "SessionStore",
    "VectorStore",
]
