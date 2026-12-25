import logging

from fastapi import APIRouter, HTTPException, Query, Request, Response
from rq import Queue, Worker

from app.infra.config import get_settings
from app.infra.redis_client import get_redis_raw
from app.adapter.whatsapp import get_provider
from app.adapter.whatsapp.sender import extract_incoming_messages
from app.adapter.worker.worker import QUEUE_NAME

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook", tags=["webhook"])


@router.get("")
def verify_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    """Meta only: called once when the webhook is registered in the Developer
    dashboard. Green API does not use this mechanism."""
    settings = get_settings()
    if hub_mode == "subscribe" and hub_verify_token == settings.whatsapp_verify_token:
        logger.info("Webhook verification berhasil")
        return Response(content=hub_challenge, media_type="text/plain")
    logger.error("Webhook verification GAGAL | hub_mode=%s", hub_mode)
    raise HTTPException(status_code=403, detail="Verifikasi token tidak cocok")


@router.post("")
async def receive_webhook(request: Request):
    """Receive incoming messages from whichever WhatsApp gateway is active.

    Verifikasi keaslian dan parsing payload keduanya didelegasikan ke provider
    so this route never has to know which gateway is in use."""
    raw_body = await request.body()
    provider = get_provider()

    if not provider.verify_webhook(request.headers, raw_body):
        logger.error("Webhook ditolak: verifikasi gagal | gerbang=%s", provider.name)
        raise HTTPException(status_code=403, detail="Permintaan tidak sah")

    payload = await request.json()
    messages = extract_incoming_messages(payload)

    if messages:
        queue = Queue(QUEUE_NAME, connection=get_redis_raw())
        _warn_if_no_worker(queue)
        for msg in messages:
            job = queue.enqueue(
                "app.adapter.worker.tasks.process_incoming_message",
                sender_id=msg.sender_id,
                message_id=msg.message_id,
                text=msg.text,
                voice_media_url=msg.media_url,
            )
            logger.info("Job di-enqueue | job_id=%s | sender=%s", job.id, msg.sender_id)

    # Always answer 200 quickly - the heavy work has moved to the worker. A
    # WhatsApp gateway redelivers the notification if the reply is slow or
    # fails.
    return Response(status_code=200)


def _warn_if_no_worker(queue: Queue) -> None:
    """Log a warning when no worker is listening on this queue.

    Without it, a mismatch between the API and the worker - a different queue
    name, a different Redis database - raises no error anywhere. The message is
    enqueued successfully, the gateway gets its 200, and it sits there forever.
    All the user sees is a bot that went quiet.

    A failure in this check must NOT fail the webhook: it is a diagnostic aid,
    not a condition for accepting a message."""
    try:
        if Worker.count(queue=queue) == 0:
            logger.warning(
                "No worker is listening on queue '%s' - messages will pile up. "
                "Run: python -m app.adapter.worker.worker",
                queue.name,
            )
    except Exception:
        logger.debug("Could not check the worker count", exc_info=True)
