from typing import Any

from pydantic import BaseModel


class WhatsAppWebhookEnvelope(BaseModel):
    """The shape of a Meta Cloud API webhook payload.

    Deliberately loose (a raw dict under 'entry') because the payload varies a
    lot - incoming messages, delivery and read receipts, and so on. The detailed
    parsing happens in the gateway adapter, not here.
    """

    object: str
    entry: list[dict[str, Any]] = []


class IncomingMessage(BaseModel):
    """One incoming message in our own shape, neutral about the gateway.

    A voice note arrives with empty text and a media_url - transcribing it
    happens later, not in the parsing layer."""

    sender_id: str
    message_id: str
    text: str
    is_voice: bool = False
    media_url: str | None = None
