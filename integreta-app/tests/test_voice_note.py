"""Tests for the voice-note use case: the order of the steps, and how failures
are translated.

The download and its SSRF guards are tested separately in
test_media_fetcher.py - here both the fetcher and the transcription provider
are fakes, so what is left to test really is just the flow.
"""

import pytest

from app.core.port import MediaFetchError, SttError
from app.core.usecase.voice_note import VoiceNoteError, VoiceNoteUseCase, guess_format

SAH = "https://sw-media.storage.greenapi.net/download/x.ogg"


class FakeMediaFetcher:
    def __init__(self, isi: bytes = b"audio", error: Exception | None = None):
        self.isi = isi
        self.error = error
        self.diminta: list[str] = []

    def fetch(self, url: str) -> bytes:
        self.diminta.append(url)
        if self.error:
            raise self.error
        return self.isi


class FakeStt:
    name = "palsu"

    def __init__(self, result: str = "text", error: Exception | None = None):
        self.result = result
        self.error = error
        self.dipanggil: list[tuple] = []

    def transcribe(self, audio, audio_format, language=None):
        self.dipanggil.append((audio, audio_format, language))
        if self.error:
            raise self.error
        return self.result


def build(stt=None, media=None, language="id") -> VoiceNoteUseCase:
    return VoiceNoteUseCase(
        stt=stt or FakeStt(), media=media or FakeMediaFetcher(), language=language
    )


class TestFlow:
    def test_the_happy_path(self):
        stt = FakeStt(result="halo dunia")
        assert build(stt=stt).transcribe_url(SAH) == "halo dunia"

    def test_format_and_language_reach_the_provider(self):
        stt = FakeStt()
        build(stt=stt).transcribe_url(SAH)
        audio, audio_format, language = stt.dipanggil[0]
        assert (audio, audio_format, language) == (b"audio", "ogg", "id")

    def test_an_empty_language_means_auto_detect(self):
        stt = FakeStt()
        build(stt=stt, language="").transcribe_url(SAH)
        assert stt.dipanggil[0][2] is None


class TestErrorTranslation:
    """Pemanggil cukup menangkap satu jenis error, tidak perlu tahu penyedia
    mana yang aktif maupun di step mana kegagalannya terjadi."""

    def test_a_provider_error_becomes_a_voice_note_error(self):
        stt = FakeStt(error=SttError("model tumbang"))
        with pytest.raises(VoiceNoteError, match="model tumbang"):
            build(stt=stt).transcribe_url(SAH)

    def test_a_failed_download_becomes_a_voice_note_error(self):
        media = FakeMediaFetcher(error=MediaFetchError("Sumber media tidak dikenal"))
        with pytest.raises(VoiceNoteError, match="tidak dikenal"):
            build(media=media).transcribe_url(SAH)

    def test_a_failed_download_never_calls_the_provider(self):
        # Transcription quota must not be burnt on a file that is not there.
        stt = FakeStt()
        media = FakeMediaFetcher(error=MediaFetchError("ditolak"))
        with pytest.raises(VoiceNoteError):
            build(stt=stt, media=media).transcribe_url(SAH)
        assert stt.dipanggil == []


class TestFormatting:
    @pytest.mark.parametrize(
        "url,harapan",
        [
            ("https://x.test/a.ogg", "ogg"),
            ("https://x.test/a.OGG", "ogg"),
            ("https://x.test/a.opus", "ogg"),
            ("https://x.test/a.mp3", "mp3"),
            ("https://x.test/a.m4a", "m4a"),
            ("https://x.test/a.wav", "wav"),
        ],
    )
    def test_from_the_extension(self, url, harapan):
        assert guess_format(url) == harapan

    @pytest.mark.parametrize("url", ["https://x.test/tanpa-ekstensi", "https://x.test/a.bin"])
    def test_unclear_falls_back_to_ogg(self, url):
        # WhatsApp mengirim voice note sebagai OGG/Opus.
        assert guess_format(url) == "ogg"
