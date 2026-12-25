import base64
import logging

import httpx

from app.infra.config import get_settings
from app.core.port import SttError

logger = logging.getLogger(__name__)

name = "openrouter"

_TIMEOUT = 60.0


def transcribe(audio: bytes, audio_format: str, language: str | None = None) -> str:
    """Transcribe through OpenRouter's audio endpoint.

    The body is JSON with base64 in ``input_audio``, NOT multipart as the
    OpenAI API uses. There is no free model here - it bills per second of
    audio, so this provider is not used during development."""
    settings = get_settings()
    if not settings.openrouter_api_key:
        raise SttError("OPENROUTER_API_KEY belum diisi")

    body = {
        "model": settings.openrouter_stt_model,
        "input_audio": {
            "data": base64.b64encode(audio).decode(),
            "format": audio_format,
        },
    }
    if language:
        body["language"] = language

    try:
        response = httpx.post(
            f"{settings.openrouter_base_url.rstrip('/')}/audio/transcriptions",
            headers={"Authorization": f"Bearer {settings.openrouter_api_key}"},
            json=body,
            timeout=_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise SttError(f"Gagal menghubungi OpenRouter: {exc}") from exc

    if response.status_code != 200:
        raise SttError(f"OpenRouter menolak: HTTP {response.status_code} {response.text[:200]}")

    teks = (response.json() or {}).get("text") or ""
    if not teks.strip():
        raise SttError("Transkripsi kosong")

    logger.info("Transkripsi selesai | penyedia=%s | panjang=%d", name, len(teks))
    return teks.strip()
