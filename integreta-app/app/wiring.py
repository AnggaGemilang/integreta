"""Composition root: the only place that knows which adapter is in play, and
the only place that knows which tenant it is assembling for.

This is the counterpart of ``cmd/api/main.go`` in the Go service this layout
follows. Every "Postgres or in-memory", "Green API or Meta", "Cloudflare or
OpenRouter" decision stops here. Nowhere in ``app/core/`` does a single line
name a provider - which is what makes swapping one a one-line change here
rather than a rewrite of the use cases.

This is also the only file outside ``app/infra/`` that reads ``Settings``.
Values from .env are turned into domain objects (FormatRules, RagSettings and
so on) and injected downwards, so the domain and the use cases stay testable
with no .env file at all.

**Tenancy lives here and nowhere else.** The repositories are classes carrying
the tenant they belong to, so every port keeps the signature it always had and
no use case - and none of the 549 tests around them - has to learn that tenants
exist. ``container(tenant_id)`` assembles one tenant's world; a route or a
worker job that has resolved a tenant asks for its container and everything
below is already bound correctly.

What this does NOT buy, and must not be mistaken for: it does not guarantee
that each repository query actually uses its tenant. That guarantee comes from
tests/test_tenant_isolation.py, which reads the SQL.
"""

import logging
import time
from dataclasses import dataclass

from app.adapter.file.document_reader import LocalDocumentReader
from app.adapter.http.media_fetcher import HttpMediaFetcher, MediaRules
from app.adapter.llm import voyage_client
from app.adapter.llm.openrouter_client import LlmConfig, OpenRouterClient
from app.adapter.postgres import tenant_repository
from app.adapter.postgres.agent_repository import AgentRepository
from app.adapter.postgres.broadcast_repository import BroadcastRepository
from app.adapter.postgres.employee_repository import EmployeeRepository
from app.adapter.postgres.export_repository import ExportRepository
from app.adapter.postgres.hr_session_repository import HrSessionRepository
from app.adapter.postgres.lesson_repository import LessonRepository
from app.adapter.postgres.log_repository import LogRepository
from app.adapter.postgres.tenant_repository import TenantRecord
from app.adapter.postgres.vector_repository import VectorRepository
from app.adapter.redis.session_repository import SessionRepository
from app.adapter.report import get_exporter
from app.adapter.stt import get_provider as get_stt_provider
from app.adapter.whatsapp import WhatsAppConfig, build_provider
from app.core.domain.hr_prompt import PromptOptions
from app.core.domain.outgoing_text import FormatRules
from app.core.port import (
    AgentCatalog,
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
from app.core.usecase.report_export import ReportExportUseCase
from app.core.usecase.voice_note import VoiceNoteUseCase
from app.infra.config import Settings, get_settings

logger = logging.getLogger(__name__)


class UnknownTenant(LookupError):
    """No tenant with that id. Raised rather than returning a default, because
    a default here would quietly serve one client's data to another."""


@dataclass(frozen=True)
class Container:
    """Everything assembled for ONE tenant, ready for the inbound adapters.

    The repositories are carried along because some admin routes really do only
    read or write one table - wrapping those in a use case of their own would
    add a layer without adding meaning. What must NOT happen is a route
    importing an adapter directly; going through here keeps the choice of
    storage, and the choice of tenant, in one place."""

    tenant: TenantRecord

    chat: ChatUseCase
    lesson: LessonUseCase
    rag: RagUseCase
    voice: VoiceNoteUseCase
    ingestion: IngestionUseCase
    reports: ReportExportUseCase
    whatsapp: WhatsAppProvider

    agents: AgentCatalog
    broadcasts: BroadcastRepository
    employees: EmployeeDirectory
    sessions: SessionStore
    conversations: ConversationLog
    vectors: VectorStore
    attempts: LessonAttemptStore
    hr_log: HrSessionLog


def format_rules(tenant: TenantRecord) -> FormatRules:
    return FormatRules(
        normalization_enabled=tenant.response_wa_normalization_enabled,
        closing_enabled=tenant.response_closing_enabled,
        bold_char=tenant.response_bold_char,
        max_chars=tenant.response_max_chars,
    )


def whatsapp_config(tenant: TenantRecord, settings: Settings) -> WhatsAppConfig:
    """The gateway credentials belong to the tenant; the Meta API version is a
    property of the API itself and stays global."""
    return WhatsAppConfig(
        provider=tenant.whatsapp_provider,
        green_api_url=tenant.green_api_url,
        green_api_id_instance=tenant.green_api_id_instance,
        green_api_token=tenant.green_api_token,
        green_api_webhook_token=tenant.green_api_webhook_token,
        whatsapp_api_version=settings.whatsapp_api_version,
        whatsapp_phone_number_id=tenant.whatsapp_phone_number_id,
        whatsapp_access_token=tenant.whatsapp_access_token,
        whatsapp_app_secret=tenant.whatsapp_app_secret,
    )


def build(tenant: TenantRecord, settings: Settings | None = None) -> Container:
    """Assemble one tenant's world from its row plus the global settings.

    Kept separate from the cached accessor below so a test can assemble a
    different variant without disturbing the one this process is using."""
    settings = settings or get_settings()
    rules = format_rules(tenant)
    test_numbers = tenant.test_numbers

    llm = OpenRouterClient(
        config=LlmConfig(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
            model=settings.openrouter_model,
            max_tokens=settings.llm_max_tokens,
            reasoning_max_tokens=settings.llm_reasoning_max_tokens,
            timeout_seconds=settings.llm_timeout_seconds,
            total_budget_seconds=settings.llm_total_budget_seconds,
        ),
        prompt_options=PromptOptions(
            perusahaan=tenant.company_name,
            structure_enabled=tenant.response_structure_enabled,
            bold_char=tenant.response_bold_char,
            italic_char=tenant.response_italic_char,
            max_chars=tenant.response_max_chars,
        ),
    )

    agents = AgentRepository(tenant.id)
    broadcasts = BroadcastRepository(tenant.id)
    employees = EmployeeRepository(tenant.id)
    attempts = LessonRepository(tenant.id)
    hr_log = HrSessionRepository(tenant.id)
    conversations = LogRepository(tenant.id)
    vectors = VectorRepository(tenant.id)
    exports = ExportRepository(tenant.id)
    sessions = SessionRepository(
        tenant.id,
        session_ttl_seconds=tenant.session_ttl_seconds,
        max_history_turns=tenant.max_history_turns,
    )

    rag = RagUseCase(
        vectors=vectors,
        embeddings=voyage_client,
        llm=llm,
        settings=RagSettings(
            top_k=tenant.retrieval_top_k,
            relevance_threshold=tenant.relevance_threshold,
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
        attempts=attempts,
        employees=employees,
        catalog=agents,
        grader=LessonGrader(
            llm=llm,
            rules=rules,
            reasoning_budget=settings.llm_reasoning_max_tokens,
        ),
        rules=rules,
        test_numbers=test_numbers,
    )

    chat = ChatUseCase(
        sessions=sessions,
        employees=employees,
        hr_log=hr_log,
        conversations=conversations,
        lesson=lesson,
        agents=agents,
        rag=rag,
        voice=voice,
        rules=rules,
        test_numbers=test_numbers,
        company_name=tenant.company_name,
    )

    return Container(
        tenant=tenant,
        chat=chat,
        lesson=lesson,
        rag=rag,
        voice=voice,
        ingestion=IngestionUseCase(
            reader=LocalDocumentReader(),
            embeddings=voyage_client,
            vectors=vectors,
            chunks=ChunkSettings(
                size_chars=settings.chunk_size_chars,
                overlap_chars=settings.chunk_overlap_chars,
            ),
        ),
        reports=ReportExportUseCase(
            queries=exports,
            exporter=get_exporter(),
            hr_log=hr_log,
            max_rows=settings.report_max_rows,
            session_ttl_seconds=tenant.session_ttl_seconds,
            timezone=tenant.report_timezone,
        ),
        whatsapp=build_provider(whatsapp_config(tenant, settings)),
        agents=agents,
        broadcasts=broadcasts,
        employees=employees,
        sessions=sessions,
        conversations=conversations,
        vectors=vectors,
        attempts=attempts,
        hr_log=hr_log,
    )


#: Berapa lama satu container dipakai ulang sebelum dirakit ulang dari baris
#: tenant yang sekarang.
#:
#: Dulu ini @lru_cache, yang tidak pernah basi. Masalahnya bukan di API - di
#: sana PATCH tenant bisa memanggil reset_containers() langsung - melainkan di
#: WORKER: ia proses terpisah, cache-nya sendiri, dan tidak ikut dibersihkan
#: oleh apa pun yang terjadi di API. Gejalanya "saya ganti token Green API,
#: dapat 200, tapi pesan WhatsApp masih dikirim pakai token lama", tanpa error
#: di mana pun, sampai worker kebetulan di-restart.
#:
#: 60 detik dipilih supaya tidak perlu ada pesan antar-proses sama sekali.
#: Mengganti setelan tenant lalu menunggu semenit jauh lebih mudah dijelaskan
#: daripada Redis pub/sub yang harus benar di dua tempat.
CONTAINER_TTL_SECONDS = 60

_containers: dict[int, tuple[float, Container]] = {}


def container(tenant_id: int) -> Container:
    """The assembly this process uses for one tenant. Built once, then reused.

    There is deliberately no zero-argument form. A caller that has not resolved
    a tenant has nothing sensible to be given, and a default would be a quiet
    way to read or write the wrong client's data."""
    now = time.monotonic()
    cached = _containers.get(tenant_id)
    if cached is not None and now - cached[0] < CONTAINER_TTL_SECONDS:
        return cached[1]

    tenant = tenant_repository.get_by_id(tenant_id)
    if tenant is None:
        # Dibuang dari cache juga: tenant yang dihapus tidak boleh terus
        # dilayani oleh salinan lama sampai TTL-nya habis.
        _containers.pop(tenant_id, None)
        raise UnknownTenant(f"No tenant with id {tenant_id}")

    assembled = build(tenant)
    _containers[tenant_id] = (now, assembled)
    logger.info("Container built | tenant=%s (%s)", tenant.slug, tenant.id)
    return assembled


def reset_containers() -> None:
    """Drop every assembled container so the next message rebuilds from the
    current tenant rows. Call after editing a tenant.

    Hanya berlaku untuk PROSES INI. Worker punya cache sendiri dan tidak ikut
    bersih - itulah yang ditangani CONTAINER_TTL_SECONDS di atas."""
    _containers.clear()
    logger.info("Containers cleared")
