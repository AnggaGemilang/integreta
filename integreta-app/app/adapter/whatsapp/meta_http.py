import logging

import httpx

from app.infra.config import get_settings

logger = logging.getLogger(__name__)


def send_text_message(to: str, body: str) -> None:
    """Kirim balasan via WhatsApp Cloud API (Meta). Dipanggil dari worker (sync)."""
    settings = get_settings()
    url = (
        f"https://graph.facebook.com/{settings.whatsapp_api_version}"
        f"/{settings.whatsapp_phone_number_id}/messages"
    )
    headers = {
        "Authorization": f"Bearer {settings.whatsapp_access_token}",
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
