"""Composition root: the only place that knows which adapter is in play.

This is the counterpart of ``cmd/api/main.go`` in the Go service this layout
follows. Every "Postgres or in-memory", "Green API or Meta", "Cloudflare or
OpenRouter" decision stops here. Nowhere in ``app/core/`` does a single line
name a provider - which is what makes swapping one a one-line change here
rather than a rewrite of the use cases.

This is also the only file outside ``app/infra/`` that reads ``Settings``.
Values from .env are turned into domain objects (FormatRules, RagSettings and
so on) and injected downwards, so the domain and the use cases stay testable
with no .env file at all.
"""

import logging
from dataclasses import dataclass
from functools import lru_cache

from app.adapter.content import lesson_catalog
from app.adapter.file.document_reader import LocalDocumentReader
from app.adapter.http.media_fetcher import HttpMediaFetcher, MediaRules
from app.adapter.llm import openrouter_client, voyage_client
from app.adapter.postgres import (
    employee_repository,
    export_repository,
    hr_session_repository,
    lesson_repository,
    log_repository,
    vector_repository,
)
from app.adapter.redis import session_repository
from app.adapter.report import get_exporter
from app.adapter.stt import get_provider as get_stt_provider
from app.adapter.whatsapp import get_provider as get_whatsapp_provider
from app.core.domain.outgoing_text import FormatRules
from app.core.port import (
    ConversationLog,
    EmployeeDirectory,
    HrSessionLog,
    LessonAttemptStore,
    SessionStore,
    VectorStore,
    WhatsAppProvider,
)
from app.core.usecase.chat import ChatUseCase
from app.core.usecase.ingestion import ChunkSettings, IngestionUseCase
from app.core.usecase.lesson import LessonUseCase
from app.core.usecase.lesson_grading import LessonGrader
from app.core.usecase.rag import RagSettings, RagUseCase
from app.core.usecase.report_export import ReportExportUseCase, use_timezone
from app.core.usecase.voice_note import VoiceNoteUseCase
from app.infra.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Container:
    """Everything assembled, ready for the inbound adapters.

    The repositories are carried along because some admin routes really do only
    read or write one table - wrapping those in a use case of their own would
    add a layer without adding meaning. What must NOT happen is a route
    importing an adapter directly; going through here keeps the choice of
    storage in one place."""

    chat: ChatUseCase
    lesson: LessonUseCase
    rag: RagUseCase
    voice: VoiceNoteUseCase
    ingestion: IngestionUseCase
    reports: ReportExportUseCase
    whatsapp: WhatsAppProvider

    employees: EmployeeDirectory
    sessions: SessionStore
    conversations: ConversationLog
    vectors: VectorStore
    attempts: LessonAttemptStore
    hr_log: HrSessionLog


def format_rules(settings: Settings) -> FormatRules:
    return FormatRules(
        normalization_enabled=settings.response_wa_normalization_enabled,
        closing_enabled=settings.response_closing_enabled,
        bold_char=settings.response_bold_char,
        max_chars=settings.response_max_chars,
    )


def build(settings: Settings | None = None) -> Container:
    """Assemble the whole application from configuration.

    Kept separate from the cached accessor below so a test can assemble a
    different variant without disturbing the one this process is using."""
    settings = settings or get_settings()
    rules = format_rules(settings)
    test_numbers = settings.test_numbers

    use_timezone(settings.report_timezone)

    rag = RagUseCase(
        vectors=vector_repository,
        embeddings=voyage_client,
        llm=openrouter_client,
        settings=RagSettings(
            top_k=settings.retrieval_top_k,
            relevance_threshold=settings.relevance_threshold,
        ),
    )

    voice = VoiceNoteUseCase(
        stt=get_stt_provider(),
        media=HttpMediaFetcher(
            MediaRules(
                allowed_hosts=tuple(
                    h.strip().rstrip("/")
                    for h in settings.voice_allowed_media_hosts.split(",")
                    if h.strip()
                ),
                max_bytes=settings.voice_max_bytes,
            )
        ),
        language=settings.stt_language,
    )

    lesson = LessonUseCase(
        attempts=lesson_repository,
        employees=employee_repository,
        catalog=lesson_catalog,
        grader=LessonGrader(
            llm=openrouter_client,
            rules=rules,
            reasoning_budget=settings.llm_reasoning_max_tokens,
        ),
        rules=rules,
        test_numbers=test_numbers,
    )

    chat = ChatUseCase(
        sessions=session_repository,
        employees=employee_repository,
        hr_log=hr_session_repository,
        conversations=log_repository,
        lesson=lesson,
        rag=rag,
        voice=voice,
        rules=rules,
        test_numbers=test_numbers,
    )

    return Container(
        chat=chat,
        lesson=lesson,
        rag=rag,
        voice=voice,
        ingestion=IngestionUseCase(
            reader=LocalDocumentReader(),
            embeddings=voyage_client,
            vectors=vector_repository,
            chunks=ChunkSettings(
                size_chars=settings.chunk_size_chars,
                overlap_chars=settings.chunk_overlap_chars,
            ),
        ),
        reports=ReportExportUseCase(
            queries=export_repository,
            exporter=get_exporter(),
            hr_log=hr_session_repository,
            max_rows=settings.report_max_rows,
            session_ttl_seconds=settings.session_ttl_seconds,
        ),
        whatsapp=get_whatsapp_provider(),
        employees=employee_repository,
        sessions=session_repository,
        conversations=log_repository,
        vectors=vector_repository,
        attempts=lesson_repository,
        hr_log=hr_session_repository,
    )


@lru_cache
def container() -> Container:
    """The assembly this process uses. Built once, then reused."""
    return build()
