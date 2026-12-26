#!/usr/bin/env python3
"""Pull incoming messages from the Green API notification queue and reply.

Used during development instead of a webhook. As long as "Webhook Url" in the
Green API console is left empty, notifications queue up and can be pulled from
here - so a development machine needs no public address, tunnel or ngrok.

It takes the same path as /webhook and /chat/ask, so there is no second
implementation free to behave differently.

    python scripts/green_api_poll.py

Stop it with Ctrl+C.
"""

import argparse
import logging
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.adapter.postgres import tenant_repository  # noqa: E402
from app.adapter.whatsapp.sender import reply_messages  # noqa: E402
from app.infra.config import get_settings  # noqa: E402
from app.infra.logging_config import setup_logging  # noqa: E402
from app.wiring import container  # noqa: E402

logger = logging.getLogger("green_api_poll")

# receiveNotification sudah long-poll di sisi server, jadi jeda ini hanya
# berlaku saat antrian kosong atau saat terjadi error.
_IDLE_SLEEP_SECONDS = 1.0
_ERROR_SLEEP_SECONDS = 5.0


def _handle(tenant_id: int, notification: dict) -> None:
    """Process one notification. Never raises - a failure is logged, so the
    loop keeps running and the notification can still be deleted."""
    c = container(tenant_id)
    body = notification.get("body", {})
    for message in c.whatsapp.parse_incoming(body):
        if message.is_voice:
            logger.info("Voice note in | from=%s", message.sender_id)
        else:
            logger.info("Message in | from=%s | text=%r", message.sender_id, message.text)

        result = c.chat.handle_incoming_message(
            message.sender_id, message.text, voice_media_url=message.media_url
        )
        reply_messages(c.whatsapp, message.sender_id, result.outgoing())
        logger.info("Replied | to=%s | status=%s", message.sender_id, result.status)


def poll_once(tenant_id: int) -> bool:
    """Pull and process one notification. True if there was one."""
    provider = container(tenant_id).whatsapp
    notification = provider.receive_notification()
    if not notification:
        return False

    receipt_id = notification.get("receiptId")
    try:
        _handle(tenant_id, notification)
    except Exception:
        logger.exception("Gagal memproses notifikasi | receiptId=%s", receipt_id)
    finally:
        # Dihapus apa pun hasilnya. Kalau tidak, Green API mengirim ulang
        # the same notification forever and the user is answered again and
        # again - a noisy failure is far worse than one lost message.
        if receipt_id is not None:
            provider.delete_notification(receipt_id)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="Proses satu notifikasi lalu berhenti")
    parser.add_argument("--tenant", default="default", help="slug tenant (default: 'default')")
    args = parser.parse_args(argv)

    settings = get_settings()
    setup_logging(settings.log_level)

    tenant = tenant_repository.get_by_slug(args.tenant)
    if tenant is None:
        print(f"Tenant '{args.tenant}' tidak ada.", file=sys.stderr)
        return 1
    if not tenant.green_api_id_instance or not tenant.green_api_token:
        print(
            f"Tenant '{tenant.slug}' belum punya kredensial Green API. "
            f"Isi lewat scripts/tenant_admin.py",
            file=sys.stderr,
        )
        return 1

    logger.info(
        "Polling Green API | tenant=%s | instance=%s",
        tenant.slug, tenant.green_api_id_instance,
    )

    while True:
        try:
            handled = poll_once(tenant.id)
        except httpx.HTTPError:
            logger.exception("Could not reach Green API, retrying shortly")
            time.sleep(_ERROR_SLEEP_SECONDS)
            continue
        except KeyboardInterrupt:
            logger.info("Stopped by the user")
            return 0

        if args.once:
            print("One notification processed." if handled else "Queue is empty.")
            return 0
        if not handled:
            time.sleep(_IDLE_SLEEP_SECONDS)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(0)
