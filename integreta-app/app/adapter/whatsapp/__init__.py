from functools import lru_cache

from app.infra.config import get_settings
from app.adapter.whatsapp import green_api, meta_cloud
from app.core.port import WhatsAppProvider

_PROVIDERS = {
    green_api.name: green_api,
    meta_cloud.name: meta_cloud,
}


@lru_cache
def get_provider() -> WhatsAppProvider:
    """Pick the WhatsApp gateway named by WHATSAPP_PROVIDER in .env.

    A typo has to fail loudly here rather than quietly fall back to a default -
    otherwise messages go out through the wrong gateway and nobody notices."""
    name = get_settings().whatsapp_provider
    try:
        return _PROVIDERS[name]
    except KeyError:
        raise ValueError(
            f"Unknown WHATSAPP_PROVIDER={name!r}. Choose from: {sorted(_PROVIDERS)}"
        ) from None
