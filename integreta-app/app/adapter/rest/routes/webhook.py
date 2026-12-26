"""Where messages from WhatsApp come in.

The path carries the tenant: /webhook/{tenant_slug}. Each tenant registers its
own URL with its own gateway instance, so an arriving notification says whose
it is before anything is read out of the body. The alternative - working the
tenant out from the payload - would mean trusting the body to say who it
belongs to, and verifying the signature with a token picked using the body the
signature is supposed to be protecting.

Nothing is verified before the slug resolves, and nothing is enqueued before
the verification passes.
"""

import logging
import secrets

from fastapi import APIRouter, HTTPException, Path, Query, Request, Response
from rq import Queue, Worker

from app.adapter.postgres import tenant_repository
from app.adapter.postgres.tenant_repository import TenantRecord
from app.adapter.whatsapp.sender import extract_incoming_messages
from app.adapter.worker.worker import QUEUE_NAME
from app.infra.redis_client import get_redis_raw
from app.wiring import container

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook", tags=["webhook"])


def _tenant_or_404(tenant_slug: str) -> TenantRecord:
    tenant = tenant_repository.get_by_slug(tenant_slug)
    if tenant is None or not tenant.is_active:
        # Identical answer for "no such tenant" and "deactivated": a webhook URL
        # is semi-public, and the difference is nobody's business.
        logger.warning("Webhook untuk tenant tidak dikenal | slug=%s", tenant_slug)
        raise HTTPException(status_code=404, detail="Tenant tidak ditemukan")
    return tenant


@router.get("/{tenant_slug}")
def verify_webhook(
    tenant_slug: str = Path(...),
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
):
    """Meta only: called once when the webhook is registered in the Developer
    dashboard. Green API does not use this mechanism."""
    tenant = _tenant_or_404(tenant_slug)
    # `tenant.whatsapp_verify_token` diperiksa kebenarannya DULU, sebelum
    # dibandingkan. Tanpa baris itu, tenant yang kolomnya masih NULL akan
    # membandingkan None == None - dan permintaan yang sama sekali tidak
    # menyertakan hub.verify_token justru LOLOS. Tenant yang baru dibuat lewat
    # API adalah tepat tenant yang kolomnya belum terisi, jadi bawaannya akan
    # menjadi "terbuka" persis pada baris yang ditulis untuk menutupnya.
    #
    # compare_digest, bukan ==, supaya lama perbandingan tidak bergantung pada
    # berapa karakter pertama yang sudah cocok.
    if (
        hub_mode == "subscribe"
        and tenant.whatsapp_verify_token
        and hub_verify_token is not None
        and secrets.compare_digest(hub_verify_token, tenant.whatsapp_verify_token)
    ):
        logger.info("Webhook verification berhasil | tenant=%s", tenant.slug)
        return Response(content=hub_challenge, media_type="text/plain")
    logger.error(
        "Webhook verification GAGAL | tenant=%s | hub_mode=%s", tenant.slug, hub_mode
    )
    raise HTTPException(status_code=403, detail="Verifikasi token tidak cocok")


@router.post("/{tenant_slug}")
async def receive_webhook(request: Request, tenant_slug: str = Path(...)):
    """Receive incoming messages for one tenant.

    Verifikasi keaslian dan parsing payload keduanya didelegasikan ke provider
    so this route never has to know which gateway is in use."""
    tenant = _tenant_or_404(tenant_slug)
    provider = container(tenant.id).whatsapp

    raw_body = await request.body()
    if not provider.verify_webhook(request.headers, raw_body):
        logger.error(
            "Webhook ditolak: verifikasi gagal | tenant=%s | gerbang=%s",
            tenant.slug, provider.name,
        )
        raise HTTPException(status_code=403, detail="Permintaan tidak sah")

    payload = await request.json()
    messages = extract_incoming_messages(provider, payload)

    if messages:
        queue = Queue(QUEUE_NAME, connection=get_redis_raw())
        _warn_if_no_worker(queue)
        for msg in messages:
            job = queue.enqueue(
                "app.adapter.worker.tasks.process_incoming_message",
                tenant_id=tenant.id,
                sender_id=msg.sender_id,
                message_id=msg.message_id,
                text=msg.text,
                voice_media_url=msg.media_url,
            )
            logger.info(
                "Job di-enqueue | job_id=%s | tenant=%s | sender=%s",
                job.id, tenant.slug, msg.sender_id,
            )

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
