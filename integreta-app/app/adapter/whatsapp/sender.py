"""Sending a turn of replies through a tenant's gateway.

Every function here takes the provider as an argument rather than looking one
up. While it looked one up, the lookup was a process-wide cache built from
.env: storage was already partitioned per tenant, but the replies themselves
all went out through the first tenant's WhatsApp instance. Passing it in makes
"which gateway" a decision of the caller, and the caller got it from the
container built for that conversation's tenant.
"""

import logging
from collections.abc import Sequence
from typing import Any
from urllib.parse import unquote, urlparse

from app.core.domain.lesson import OutgoingMessage, TextMessage
from app.core.domain.whatsapp import IncomingMessage
from app.core.port import WhatsAppProvider

# Used when a material URL does not end in anything resembling a file name.
# Green API requires fileName, and the recipient's app uses its extension to
# decide whether to show an image or an attachment.
_FALLBACK_FILENAME = {"image": "gambar.jpg", "video": "video.mp4"}

logger = logging.getLogger(__name__)


def extract_incoming_messages(
    provider: WhatsAppProvider, payload: dict[str, Any]
) -> list[IncomingMessage]:
    """Parse an incoming payload through this tenant's gateway.

    Payloads that are not incoming messages - delivery receipts, read receipts -
    produce an empty list rather than an error."""
    messages = provider.parse_incoming(payload)

    if messages:
        logger.info(
            "Webhook: %d message(s) received from %s",
            len(messages), [m.sender_id for m in messages],
        )
    else:
        logger.debug("Webhook received, but nothing in it needs processing")

    return messages


def reply(provider: WhatsAppProvider, sender_id: str, text: str) -> None:
    provider.send_text(to=sender_id, body=text)


def _filename_from_url(url: str, media_type: str) -> str:
    """Guess a file name from the material URL.

    Taken from the URL rather than invented, so the recipient sees the same
    name as the source has. When the URL does not end in a recognisable file
    name (it ends in a query string, say), a fallback is used whose extension
    matches the media type."""
    name = unquote(urlparse(url).path.rsplit("/", 1)[-1]).strip()
    if "." not in name or len(name) < 3:
        return _FALLBACK_FILENAME.get(media_type, "berkas")
    return name


def reply_messages(
    provider: WhatsAppProvider, sender_id: str, messages: Sequence[OutgoingMessage]
) -> None:
    """Send one turn of replies, which may consist of several messages.

    A lesson turn really does send the image and then its question as two
    separate messages - the order is preserved because the question refers to
    the image above it.

    One failure does NOT stop the rest: media that cannot be sent (a dead URL,
    a file too large) must not take the question down with it, or the
    participant waits for a message that never arrives."""
    for message in messages:
        try:
            if isinstance(message, TextMessage):
                provider.send_text(to=sender_id, body=message.text)
            else:
                provider.send_file_by_url(
                    to=sender_id,
                    url=message.url,
                    filename=_filename_from_url(message.url, message.type),
                    caption=message.caption,
                )
        except Exception:
            logger.exception(
                "Failed to send one message | to=%s | type=%s", sender_id, message.type
            )
