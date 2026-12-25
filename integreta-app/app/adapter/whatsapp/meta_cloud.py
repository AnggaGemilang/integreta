import hashlib
import hmac
import logging
from collections.abc import Mapping
from typing import Any

from app.infra.config import get_settings
from app.adapter.whatsapp.meta_http import send_text_message
from app.core.domain.whatsapp import IncomingMessage

logger = logging.getLogger(__name__)


def verify_webhook(headers: Mapping[str, str], raw_body: bytes) -> bool:
    """Meta signs the body with the app secret, sent in X-Hub-Signature-256."""
    secret = get_settings().whatsapp_app_secret
    if not secret:
        logger.warning("WHATSAPP_APP_SECRET kosong - signature TIDAK diverifikasi")
        return True

    diterima = headers.get("x-hub-signature-256") or headers.get("X-Hub-Signature-256") or ""
    if not diterima.startswith("sha256="):
        return False
    diharapkan = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(diharapkan, diterima.removeprefix("sha256="))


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


def send_text(to: str, body: str) -> None:
    send_text_message(to=to, body=body)


def send_file_by_url(to: str, url: str, filename: str, caption: str | None = None) -> None:
    # Meta does not accept a URL for media: the file has to be uploaded to the
    # /media endpoint first to get an id, and that id is what gets sent.
    # Belum dibutuhkan sampai lesson berjalan di produksi.
    raise NotImplementedError(
        "Kirim media lewat Meta Cloud API belum diimplementasikan - butuh unggah "
        "ke /media dulu untuk mendapat media id."
    )


name = "meta_cloud"
