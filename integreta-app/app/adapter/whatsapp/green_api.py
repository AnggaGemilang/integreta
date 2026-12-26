"""The Green API gateway, holding one tenant's instance credentials.

A class rather than a module of functions, because the credentials are
per-tenant. While this was a module reading get_settings() at call time, every
tenant's outgoing message would have gone out through whichever instance .env
named - data partitioned correctly in the database while the replies were
delivered to the wrong company's WhatsApp number.

Parsing stays at module level: it reads no credentials, and tests exercise it
directly.
"""

import hmac
import logging
import re
from collections.abc import Mapping
from typing import Any

import httpx

from app.core.domain.whatsapp import IncomingMessage

logger = logging.getLogger(__name__)

name = "green_api"

# Green API marks one-to-one chats with this suffix; groups use @g.us and are
# deliberately not served.
_CHAT_SUFFIX = "@c.us"
_CHAT_RE = re.compile(r"^\d{8,15}@c\.us$")

_MAX_TEXT_CHARS = 4000


def phone_from_chat_id(chat_id: str) -> str:
    """``6281234567890@c.us`` -> ``6281234567890``."""
    return chat_id.removesuffix(_CHAT_SUFFIX)


def chat_id_from_phone(phone: str) -> str:
    """The reverse. Safe to call on a value that is already a chat id."""
    return phone if phone.endswith(_CHAT_SUFFIX) else f"{phone}{_CHAT_SUFFIX}"


def _extract_text(message_data: dict[str, Any]) -> str | None:
    """Pull the text out according to the message type.

    Green API uses two different shapes for the same thing: ``textMessage``
    for plain text, and ``extendedTextMessage`` when the message contains
    a link or a quote."""
    tipe = message_data.get("typeMessage")
    if tipe == "textMessage":
        return message_data.get("textMessageData", {}).get("textMessage")
    if tipe == "extendedTextMessage":
        return message_data.get("extendedTextMessageData", {}).get("text")
    return None


def parse_incoming(payload: dict[str, Any]) -> list[IncomingMessage]:
    """Turn one Green API notification into our own shape.

    Satu notifikasi berisi paling banyak satu pesan, tapi kembaliannya tetap
    a list so the contract matches Meta, which can send several at once."""
    if payload.get("typeWebhook") != "incomingMessageReceived":
        logger.debug("Notifikasi bukan pesan masuk diabaikan | type=%s", payload.get("typeWebhook"))
        return []

    chat_id = payload.get("senderData", {}).get("chatId")
    message_id = payload.get("idMessage")

    if not isinstance(chat_id, str) or not _CHAT_RE.match(chat_id):
        logger.debug("chatId diabaikan (bukan chat perorangan) | chatId=%r", chat_id)
        return []
    if not isinstance(message_id, str) or not message_id:
        logger.warning("Notifikasi tanpa idMessage diabaikan")
        return []

    message_data = payload.get("messageData", {})
    tipe = message_data.get("typeMessage")

    if tipe == "audioMessage":
        media_url = message_data.get("fileMessageData", {}).get("downloadUrl")
        if not media_url:
            logger.warning("Voice note tanpa downloadUrl diabaikan | id=%s", message_id)
            return []
        return [
            IncomingMessage(
                sender_id=phone_from_chat_id(chat_id),
                message_id=message_id,
                text="",
                is_voice=True,
                media_url=media_url,
            )
        ]

    text = _extract_text(message_data)
    if not isinstance(text, str) or not text.strip():
        logger.debug("Pesan tanpa teks diabaikan | type=%s", tipe)
        return []
    if len(text) > _MAX_TEXT_CHARS:
        # The same cap the old bridge used. A message this long is not a real
        # question, and passing it on only burns embedding quota.
        logger.warning("Pesan terlalu panjang diabaikan | panjang=%d", len(text))
        return []

    return [
        IncomingMessage(
            sender_id=phone_from_chat_id(chat_id),
            message_id=message_id,
            text=text.strip(),
        )
    ]


class GreenApiProvider:
    name = name

    def __init__(
        self,
        url: str,
        id_instance: str | None,
        token: str | None,
        webhook_token: str | None = None,
    ) -> None:
        self._url = (url or "").rstrip("/")
        self._id_instance = id_instance or ""
        self._token = token or ""
        self._webhook_token = webhook_token or ""

    def verify_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> bool:
        """Green API sends the token as-is in the Authorization header.

        Token kosong berarti verifikasi dilewati - hanya untuk development
        lokal, and logged as a warning so it cannot slip quietly into
        production."""
        if not self._webhook_token:
            logger.warning("Webhook token tenant kosong - webhook TIDAK diverifikasi")
            return True

        diterima = headers.get("authorization") or headers.get("Authorization") or ""
        diterima = diterima.removeprefix("Bearer ").strip()
        return hmac.compare_digest(diterima, self._webhook_token)

    def parse_incoming(self, payload: dict[str, Any]) -> list[IncomingMessage]:
        return parse_incoming(payload)

    def _endpoint(self, method: str) -> str:
        return f"{self._url}/waInstance{self._id_instance}/{method}/{self._token}"

    def _post(self, method: str, body: dict[str, Any]) -> dict[str, Any]:
        url = self._endpoint(method)
        try:
            response = httpx.post(url, json=body, timeout=20.0)
            response.raise_for_status()
        except httpx.HTTPStatusError as e:
            # The URL contains the token - it must never be logged.
            logger.error(
                "Green API menolak %s | status=%d | body=%s",
                method, e.response.status_code, e.response.text,
            )
            raise
        except Exception:
            logger.error("Gagal memanggil Green API %s", method, exc_info=True)
            raise
        return response.json()

    def send_text(self, to: str, body: str) -> None:
        data = self._post("sendMessage", {"chatId": chat_id_from_phone(to), "message": body})
        logger.info("Pesan terkirim | to=%s | idMessage=%s", to, data.get("idMessage"))

    def send_file_by_url(
        self, to: str, url: str, filename: str, caption: str | None = None
    ) -> None:
        body: dict[str, Any] = {
            "chatId": chat_id_from_phone(to),
            "urlFile": url,
            "fileName": filename,
        }
        if caption:
            body["caption"] = caption
        data = self._post("sendFileByUrl", body)
        logger.info("Berkas terkirim | to=%s | idMessage=%s", to, data.get("idMessage"))

    def receive_notification(self) -> dict[str, Any] | None:
        """Pull one notification from the Green API queue.

        Used by the polling mode during development: as long as the Webhook Url
        in the console is left empty, notifications queue up here. That means a
        development machine needs no public address, tunnel or ngrok.

        Returns ``None`` when the queue is empty."""
        response = httpx.get(self._endpoint("receiveNotification"), timeout=30.0)
        response.raise_for_status()

        # An empty queue answers with an empty body - not "null", not "{}".
        # Calling .json() on that raises JSONDecodeError, so it is caught first.
        if not response.text.strip():
            return None

        return response.json() or None

    def delete_notification(self, receipt_id: int) -> None:
        """Delete a notification that has been processed.

        It MUST be called after successful processing - otherwise the same one
        is redelivered forever and the bot replies again and again."""
        url = self._endpoint("deleteNotification") + f"/{receipt_id}"
        httpx.delete(url, timeout=20.0).raise_for_status()
