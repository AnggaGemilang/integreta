import base64
import logging

import httpx

from app.infra.config import get_settings
from app.core.port import SttError

logger = logging.getLogger(__name__)

name = "cloudflare"

_TIMEOUT = 60.0


def transcribe(audio: bytes, audio_format: str, language: str | None = None) -> str:
    """Transkripsi lewat Cloudflare Workers AI.

    Model Whisper di Workers AI menerima audio sebagai string base64 di dalam
    JSON. The ``audio_format`` and ``language`` parameters are unused - the
    model detects both itself and offers no option for them. They stay in the
    signature so every provider looks the same."""
    settings = get_settings()
    if not settings.cloudflare_account_id or not settings.cloudflare_api_token:
        raise SttError("CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN belum diisi")

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/"
        f"{settings.cloudflare_account_id}/ai/run/{settings.cloudflare_stt_model}"
    )
    try:
        response = httpx.post(
            url,
            headers={"Authorization": f"Bearer {settings.cloudflare_api_token}"},
            json={"audio": base64.b64encode(audio).decode()},
            timeout=_TIMEOUT,
        )
    except httpx.HTTPError as exc:
        raise SttError(f"Gagal menghubungi Workers AI: {exc}") from exc

    if response.status_code != 200:
        # Do not print the URL - there is no token in it, but the account id
        # does not belong in the log either.
        raise SttError(f"Workers AI menolak: HTTP {response.status_code} {response.text[:200]}")

    data = response.json()
    if not data.get("success"):
        raise SttError(f"Workers AI gagal: {data.get('errors')}")

    teks = (data.get("result") or {}).get("text") or ""
    if not teks.strip():
        raise SttError("Transkripsi kosong")

    logger.info("Transkripsi selesai | penyedia=%s | panjang=%d", name, len(teks))
    return teks.strip()
