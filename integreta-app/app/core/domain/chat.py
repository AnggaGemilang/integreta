from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.core.domain.lesson import OutgoingMessage, TextMessage


class ChatTurn(BaseModel):
    role: str  # "user" | "bot"
    text: str


class SessionData(BaseModel):
    sender_id: str
    history: list[ChatTurn] = []


class RetrievedChunk(BaseModel):
    document_title: str
    content: str
    similarity: float


class LlmUsage(BaseModel):
    model: str
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int


class RagAnswer(BaseModel):
    answer: str
    escalated: bool
    top_similarity: float
    matched_chunks: list[RetrievedChunk]
    usage: LlmUsage | None = None  # None when escalated=True (no LLM call was made)


class ChatAskRequest(BaseModel):
    session_id: str
    question: str


class ChatAskResponse(BaseModel):
    """The one response shape, used by the WhatsApp webhook path as well as
    /chat/ask, so both go through exactly the same registered-number and
    session gate - one path, not two implementations."""

    #: The whole reply as one piece of text. Always filled in, including for a
    #: lesson turn that really consists of several messages - there it holds the
    #: text and captions joined together. Existing readers need no change.
    reply: str
    #: The reply in its own shape: several messages in order, possibly images
    #: or video. A lesson turn really does send the image and then the question
    #: as two separate messages, and flattening them into one string would lose
    #: the image.
    #:
    #: Empty means the reply is just one ordinary piece of text - use
    #: ``outgoing()`` so senders never have to tell the two apart.
    messages: list[OutgoingMessage] = []
    status: Literal[
        "greeted",
        "not_registered",
        "answered",
        "session_ended",
        "lesson_started",
        "lesson_step",
        "lesson_completed",
    ]
    escalated: bool | None = None
    top_similarity: float | None = None
    matched_chunks: list[RetrievedChunk] = []
    usage: LlmUsage | None = None

    def outgoing(self) -> list[OutgoingMessage]:
        """The messages to send, whatever shape the reply took.

        The single place where "one text" versus "several messages" is
        resolved. If every sender (worker, poller, script) decided for itself,
        sooner or later one of them would forget to send the image."""
        if self.messages:
            return list(self.messages)
        return [TextMessage(text=self.reply)] if self.reply.strip() else []


class DocumentOut(BaseModel):
    id: int
    title: str
    source_path: str | None
    version: str | None
    uploaded_at: datetime
    chunk_count: int
    #: Agent tanya jawab yang memakai dokumen ini. Kosong berarti tidak ada
    #: yang menyebutnya secara khusus - dan karena agent tanpa daftar dokumen
    #: membaca semuanya, kosong di sini TIDAK berarti dokumennya tak terpakai.
    used_by: list[str] = []


class ConversationLogOut(BaseModel):
    id: int
    sender_id: str
    #: The HR session this question was asked in. None for older rows, written
    #: before sessions were stored in Postgres.
    session_id: str | None = None
    question: str
    answer: str | None
    escalated: bool
    #: "answered" | "escalated" | "no_basis" | "failed". None for older rows.
    #: More honest than `escalated` alone - see app/core/domain/answer_outcome.py.
    outcome: str | None = None
    top_similarity: float | None
    model_used: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    reasoning_tokens: int | None
    created_at: datetime


class ConversationLogPage(BaseModel):
    """A wrapper carrying the total, so the dashboard can work out the page
    count. A bare array is not enough - the number of rows returned equals the
    limit, not the real total."""

    items: list[ConversationLogOut]
    total: int
    limit: int
    offset: int


class SessionOut(BaseModel):
    sender_id: str
    history: list[ChatTurn]


class SessionSummary(BaseModel):
    """A summary of an active session for the dashboard list. ttl_seconds is
    how much life the session has left in Redis - after that it disappears on
    its own."""

    sender_id: str
    turn_count: int
    ttl_seconds: int
