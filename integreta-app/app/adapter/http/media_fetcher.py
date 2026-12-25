"""Fetching media files from the WhatsApp gateway, with the guards that go
with it.

The URLs fetched here come from a third party, inside a webhook payload.
Fetching them unrestricted means anyone who can message the bot could point our
server at an internal address - an SSRF hole. So only hosts on the allowlist
are fetched, redirects are refused, and the size is capped.

Those rules live in the adapter rather than the use case because their shape is
genuinely HTTP: scheme, host, redirect status, body length. The voice-note use
case only needs the bytes, or a clear failure.
"""

import logging
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from app.core.port import MediaFetchError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MediaRules:
    """Download limits, as a value so they can be tested without an .env."""

    #: The hosts that may be contacted, including the https scheme.
    allowed_hosts: tuple[str, ...] = ()
    max_bytes: int = 10_485_760
    timeout_seconds: float = 30.0


class HttpMediaFetcher:
    def __init__(self, rules: MediaRules) -> None:
        self._rules = rules

    def fetch(self, url: str) -> bytes:
        rules = self._rules
        if not rules.allowed_hosts:
            raise MediaFetchError("VOICE_ALLOWED_MEDIA_HOSTS belum diisi")

        parsed = urlparse(url)
        if parsed.username or parsed.password:
            raise MediaFetchError("URL media memuat kredensial, ditolak")
        if not self._host_allowed(parsed):
            logger.warning("Media host refused | host=%s", parsed.netloc)
            raise MediaFetchError("Sumber media tidak dikenal")

        try:
            # follow_redirects=False is deliberate: a redirect could point at
            # any host at all and walk straight past the allowlist above.
            response = httpx.get(url, timeout=rules.timeout_seconds, follow_redirects=False)
        except httpx.HTTPError as exc:
            raise MediaFetchError(f"Gagal mengunduh media: {exc}") from exc

        if response.status_code in (301, 302, 303, 307, 308):
            raise MediaFetchError("Sumber media mengalihkan permintaan, ditolak")
        if response.status_code != 200:
            raise MediaFetchError(f"Gagal mengunduh media: HTTP {response.status_code}")

        body = response.content
        if len(body) > rules.max_bytes:
            raise MediaFetchError("Pesan suaranya terlalu panjang")
        if not body:
            raise MediaFetchError("Berkas media kosong")
        return body

    def _host_allowed(self, parsed) -> bool:
        return parsed.scheme == "https" and f"https://{parsed.netloc}" in self._rules.allowed_hosts
