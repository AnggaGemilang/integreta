"""Contracts for the outside services the core needs: the WhatsApp gateway,
speech-to-text, the language model, embeddings, and the report destination.

They live in one file because they share a shape: the core states what it
needs, an adapter supplies it. Swapping a provider means writing one new
adapter and changing one line in the composition root - no use case is
touched. That was the requirement from the start: the code has to come apart
and go back together without a rewrite when a provider changes.
"""

from collections.abc import Mapping
from typing import Any, Protocol

from app.core.domain.chat import LlmUsage
from app.core.domain.hr_prompt import PromptOptions
from app.core.domain.whatsapp import IncomingMessage


class WhatsAppProvider(Protocol):
    """One WhatsApp gateway.

    There are two implementations because development and production use
    different gateways: Green API during development (no Meta approval needed,
    an ordinary number works straight away), Meta Cloud API in production.
    Both sit behind this contract so the core never learns which one is
    active."""

    name: str

    def verify_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> bool:
        """Check that a webhook request is genuine.

        Each gateway does this its own way - Meta signs the body with HMAC,
        Green API sends a token in the Authorization header. The webhook route
        must not know the difference, so that swapping gateways never touches
        the HTTP layer."""
        ...

    def parse_incoming(self, payload: dict[str, Any]) -> list[IncomingMessage]:
        """Turn a raw gateway payload into our own shape.

        Returns an empty list - rather than raising - for payloads that simply
        are not incoming messages (delivery status, read receipts, and so on).
        Those are normal traffic and must never fail the webhook."""
        ...

    def send_text(self, to: str, body: str) -> None:
        """Send a text message. ``to`` is always a bare number with no suffix,
        e.g. ``6281234567890`` - gateway-specific formatting belongs in each
        implementation."""
        ...

    def send_file_by_url(
        self, to: str, url: str, filename: str, caption: str | None = None
    ) -> None:
        """Send an image, video or file from a public URL. Lesson material
        depends on this."""
        ...


class SttProvider(Protocol):
    """One speech-to-text provider.

    The surface is deliberately as narrow as possible - bytes in, text out.
    Downloading the media, the SSRF guard, the size cap and the format guess
    are NOT here; they live in the voice-note use case and its HTTP adapter.
    Swapping providers therefore touches no line of the security code."""

    name: str

    def transcribe(self, audio: bytes, audio_format: str, language: str | None = None) -> str:
        """Turn audio into text.

        :param audio: the raw audio file contents.
        :param audio_format: extension without the dot, e.g. ``ogg``, ``mp3``.
        :param language: ISO-639-1 code such as ``id``. ``None`` auto-detects.
        :returns: the transcript, already stripped of surrounding whitespace.
        :raises SttError: if the provider refuses or the result is unusable.
        """
        ...


class SttError(RuntimeError):
    """A transcription failure, already translated from the provider's own
    error type.

    Callers only need to catch this; they never have to know which provider is
    active or what its errors look like."""


class LanguageModel(Protocol):
    """The language model that writes answers and grades free-text replies."""

    def generate_answer(
        self,
        question: str,
        context_chunks: list[str],
        history: list[tuple[str, str]],
        prompt: "PromptOptions | None" = None,
    ) -> tuple[str, LlmUsage]:
        """Compose an HR answer from the document chunks provided.

        `prompt` lets one agent speak differently from another. None keeps the
        options the client was built with, which is what every caller that has
        no agent in hand should pass."""
        ...

    def complete(self, messages: list[dict], max_tokens: int | None = None) -> str | None:
        """One raw call, used by the lesson grader.

        Returns None when the model produces no content - a NORMAL outcome on
        free models that spend their whole token budget reasoning. The caller
        has to handle it rather than treat it as an error."""
        ...


class EmbeddingModel(Protocol):
    """Turns text into vectors for document search."""

    def embed_query(self, text: str) -> list[float]: ...
    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...


class MediaFetchError(RuntimeError):
    """The media could not be fetched. The type belongs to the contract - not
    to any one adapter - so a use case can catch it without importing an
    adapter."""


class MediaFetcher(Protocol):
    """Downloads the media file from the URL the WhatsApp gateway hands us.

    Kept separate from the voice-note use case so the guards - host allowlist,
    redirect refusal, size cap - can be tested without a network, and so a real
    download can be replaced by a recorder in tests."""

    def fetch(self, url: str) -> bytes: ...


class ReportExporter(Protocol):
    """One destination for an exported report.

    It deliberately has a single operation: REPLACE a whole sheet. "Append
    rows" looks cheaper, but it makes the result depend on whatever is already
    there - a repeated export duplicates rows, and an export that fails midway
    leaves half the data behind, indistinguishable from a complete one.
    Replacing always lands on the same state as Postgres, however many times
    it runs."""

    name: str

    def replace_tab(self, tab: str, header: list[str], rows: list[list[str]]) -> int:
        """Replace a whole sheet. Returns the number of data rows."""
        ...


class ReportError(RuntimeError):
    """The export failed. No data was lost - Postgres remains the source of
    truth and the export can simply be run again."""
