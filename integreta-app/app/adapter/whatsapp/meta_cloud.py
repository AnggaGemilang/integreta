"""The Meta Cloud API gateway, holding one tenant's credentials.

A class for the same reason as GreenApiProvider: the phone number id and access
token belong to a client, not to the deployment.

The HTTP call used to live in meta_http.py, whose only job was to read settings
and post. With the credentials arriving as arguments there is nothing left for
that indirection to do.
"""

import hashlib
import hmac
import logging
from collections.abc import Mapping
from typing import Any

import httpx

from app.core.domain.whatsapp import IncomingMessage

logger = logging.getLogger(__name__)

name = "meta_cloud"


def parse_incoming(payload: dict[str, Any]) -> list[IncomingMessage]:
    """Payload Meta bisa berisi pesan masuk ATAU status update (terkirim/dibaca).
    Yang bukan pesan teks masuk diabaikan, bukan dianggap error."""
    logger.trace("Payload webhook mentah | payload=%r", payload)

    messages: list[IncomingMessage] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []):
                if msg.get("type") != "text":
                    logger.debug("Pesan non-teks diabaikan | type=%s", msg.get("type"))
                    continue
                messages.append(
                    IncomingMessage(
                        sender_id=msg["from"],
                        message_id=msg["id"],
                        text=msg.get("text", {}).get("body", ""),
                    )
                )
    return messages


class MetaCloudProvider:
    name = name

    def __init__(
        self,
        api_version: str,
        phone_number_id: str | None,
        access_token: str | None,
        app_secret: str | None = None,
    ) -> None:
        self._api_version = api_version
        self._phone_number_id = phone_number_id or ""
        self._access_token = access_token or ""
        self._app_secret = app_secret or ""

    def verify_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> bool:
        """Meta signs the body with the app secret, sent in X-Hub-Signature-256."""
        if not self._app_secret:
            logger.warning("App secret tenant kosong - signature TIDAK diverifikasi")
            return True

        diterima = (
            headers.get("x-hub-signature-256") or headers.get("X-Hub-Signature-256") or ""
        )
        if not diterima.startswith("sha256="):
            return False
        diharapkan = hmac.new(self._app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(diharapkan, diterima.removeprefix("sha256="))

    def parse_incoming(self, payload: dict[str, Any]) -> list[IncomingMessage]:
        return parse_incoming(payload)

    def send_text(self, to: str, body: str) -> None:
        """Kirim balasan via WhatsApp Cloud API (Meta). Dipanggil dari worker (sync).

        Note for the broadcast feature: outside the 24-hour window since the
        recipient's last message, Meta rejects free-form text - only an approved
        template may be sent. This method has no template support, so a
        server-initiated first message will fail here until it does."""
        url = (
            f"https://graph.facebook.com/{self._api_version}"
            f"/{self._phone_number_id}/messages"
        )
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": body},
        }
        logger.debug("Mengirim pesan WA | to=%s | panjang_body=%d", to, len(body))
        try:
            response = httpx.post(url, headers=headers, json=payload, timeout=15.0)
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            logger.error(
                "WhatsApp API menolak pesan | to=%s | status=%d | body=%s",
                to, e.response.status_code, e.response.text,
            )
            raise
        except Exception:
            logger.error("Gagal kirim pesan WA | to=%s", to, exc_info=True)
            raise
        else:
            logger.info("Pesan WA terkirim | to=%s", to)

    def send_file_by_url(
        self, to: str, url: str, filename: str, caption: str | None = None
    ) -> None:
        # Meta does not accept a URL for media: the file has to be uploaded to
        # the /media endpoint first to get an id, and that id is what gets sent.
        # Belum dibutuhkan sampai lesson berjalan di produksi.
        raise NotImplementedError(
            "Kirim media lewat Meta Cloud API belum diimplementasikan - butuh unggah "
            "ke /media dulu untuk mendapat media id."
        )
