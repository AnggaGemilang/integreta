"""The contracts between the core and the outside world.

Two files, two directions:

- ``repositories`` - where the core keeps and reads its state.
- ``providers``    - the outside services the core needs in order to work.

Both are OWNED by the core; adapters obey their shape, never the other way
round. ``tests/test_architecture.py`` enforces that no module under
``app/core/`` imports ``app/adapter/`` - break the rule and a test fails,
instead of it being a note in a document nobody reads.
"""

from app.core.port.providers import (
    EmbeddingModel,
    LanguageModel,
    MediaFetchError,
    MediaFetcher,
    ReportError,
    ReportExporter,
    SttError,
    SttProvider,
    WhatsAppProvider,
)
from app.core.port.repositories import (
    ConversationLog,
    EmployeeDirectory,
    HrSessionLog,
    LessonAttemptStore,
    LessonCatalog,
    ReportQuery,
    SessionStore,
    VectorStore,
)

__all__ = [
    "ConversationLog",
    "EmbeddingModel",
    "EmployeeDirectory",
    "HrSessionLog",
    "LanguageModel",
    "LessonAttemptStore",
    "LessonCatalog",
    "MediaFetchError",
    "MediaFetcher",
    "ReportError",
    "ReportExporter",
    "ReportQuery",
    "SessionStore",
    "SttError",
    "SttProvider",
    "VectorStore",
    "WhatsAppProvider",
]
