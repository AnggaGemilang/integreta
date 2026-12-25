"""Turning one voice note into text.

The download itself lives in an adapter (``app/adapter/http/media_fetcher.py``)
because the SSRF guards - the host allowlist, refusing redirects, the size cap -
are an HTTP concern, not a business rule. What stays here: the order of the
steps, guessing the audio format, and translating any failure into one error
worth showing the user.
"""

import logging
from urllib.parse import urlparse

from app.core.port import MediaFetchError, MediaFetcher, SttError, SttProvider

logger = logging.getLogger(__name__)

# Extensions treated as audio, used to guess the format from the URL.
_FORMAT_BY_EXTENSION = {
    "ogg": "ogg", "oga": "ogg", "opus": "ogg",
    "mp3": "mp3", "m4a": "m4a", "mp4": "m4a",
    "wav": "wav", "webm": "webm", "aac": "aac", "flac": "flac",
}
_DEFAULT_FORMAT = "ogg"  # WhatsApp sends voice notes as OGG/Opus


class VoiceNoteError(RuntimeError):
    """The voice note could not be processed. The message is fit to show the user."""


def guess_format(url: str) -> str:
    """Work out the format from the URL extension, falling back to OGG."""
    extension = urlparse(url).path.rsplit(".", 1)[-1].lower()
    return _FORMAT_BY_EXTENSION.get(extension, _DEFAULT_FORMAT)


class VoiceNoteUseCase:
    def __init__(
        self, *, stt: SttProvider, media: MediaFetcher, language: str | None = None
    ) -> None:
        self._stt = stt
        self._media = media
        self._language = language or None

    def transcribe_url(self, media_url: str) -> str:
        """Download, then transcribe, one voice note.

        Every failure - download or transcription - comes out as a
        VoiceNoteError, so the caller never has to know which provider is
        active or what its errors look like."""
        try:
            audio = self._media.fetch(media_url)
        except MediaFetchError as exc:
            raise VoiceNoteError(str(exc)) from exc

        logger.info("Transcribing voice note | size=%d bytes", len(audio))
        try:
            return self._stt.transcribe(
                audio,
                audio_format=guess_format(media_url),
                language=self._language,
            )
        except SttError as exc:
            raise VoiceNoteError(str(exc)) from exc
