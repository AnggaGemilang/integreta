"""Choosing and building a tenant's WhatsApp gateway.

This used to be an @lru_cache with no arguments, which is the right shape only
while there is one set of credentials for the whole process. It is now built
per tenant from that tenant's row, and app/wiring.py keeps the instance on the
container so every send goes through the gateway belonging to the tenant whose
conversation it is.
"""

from dataclasses import dataclass, field

from app.adapter.whatsapp.green_api import GreenApiProvider
from app.adapter.whatsapp.meta_cloud import MetaCloudProvider
from app.core.port import WhatsAppProvider


@dataclass(frozen=True)
class WhatsAppConfig:
    """One tenant's gateway credentials.

    Secrets carry repr=False: this object is passed around at startup and ends
    up in tracebacks, and an access token in a log file is forever."""

    provider: str = "green_api"

    green_api_url: str = "https://api.green-api.com"
    green_api_id_instance: str | None = None
    green_api_token: str | None = field(repr=False, default=None)
    green_api_webhook_token: str | None = field(repr=False, default=None)

    whatsapp_api_version: str = "v21.0"
    whatsapp_phone_number_id: str | None = None
    whatsapp_access_token: str | None = field(repr=False, default=None)
    whatsapp_app_secret: str | None = field(repr=False, default=None)


def build_provider(config: WhatsAppConfig) -> WhatsAppProvider:
    """Build the gateway this tenant uses.

    An unknown name fails loudly rather than quietly falling back to a default:
    a silent fallback would send one tenant's messages through another
    gateway, and nothing downstream would report it."""
    if config.provider == "green_api":
        return GreenApiProvider(
            url=config.green_api_url,
            id_instance=config.green_api_id_instance,
            token=config.green_api_token,
            webhook_token=config.green_api_webhook_token,
        )
    if config.provider == "meta_cloud":
        return MetaCloudProvider(
            api_version=config.whatsapp_api_version,
            phone_number_id=config.whatsapp_phone_number_id,
            access_token=config.whatsapp_access_token,
            app_secret=config.whatsapp_app_secret,
        )
    raise ValueError(
        f"Unknown WhatsApp provider {config.provider!r}. "
        f"Choose from: ['green_api', 'meta_cloud']"
    )
