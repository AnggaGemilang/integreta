import logging

from app.adapter.whatsapp.sender import reply_messages
from app.wiring import container

logger = logging.getLogger(__name__)


def process_incoming_message(
    tenant_id: int,
    sender_id: str,
    message_id: str,
    text: str,
    voice_media_url: str | None = None,
) -> None:
    """The job an RQ worker runs.

    Enqueued by the webhook handler rather than called directly, so the webhook
    can ACK quickly. It goes through the same chat use case as /chat/ask, so the
    registered-number and session gates behave identically on both paths - one
    path, not two implementations.

    tenant_id travels in the payload rather than being inferred here. The
    worker serves every tenant from one process, and the reply goes out through
    that tenant's gateway - so this is the argument that decides which company's
    WhatsApp number the answer appears from."""
    logger.info(
        "Job picked up | tenant=%s | message_id=%s | sender=%s",
        tenant_id, message_id, sender_id,
    )
    try:
        c = container(tenant_id)
        result = c.chat.handle_incoming_message(
            sender_id, text, voice_media_url=voice_media_url
        )
        # outgoing() decides the shape - one plain text, or several lesson
        # messages complete with their images.
        reply_messages(c.whatsapp, sender_id, result.outgoing())
    except Exception:
        logger.exception("Failed to process message %s from %s", message_id, sender_id)
        raise
    else:
        logger.info(
            "Job done | message_id=%s | sender=%s | status=%s",
            message_id, sender_id, result.status,
        )
