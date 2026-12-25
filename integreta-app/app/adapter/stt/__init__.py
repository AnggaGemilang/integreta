from functools import lru_cache

from app.infra.config import get_settings
from app.adapter.stt import cloudflare, openrouter
from app.core.port import SttError, SttProvider

_PROVIDERS = {
    cloudflare.name: cloudflare,
    openrouter.name: openrouter,
}

__all__ = ["SttError", "SttProvider", "get_provider"]


@lru_cache
def get_provider() -> SttProvider:
    """Pick the speech-to-text provider named by STT_PROVIDER in .env.

    A typo has to fail loudly here rather than quietly fall back to a default -
    otherwise voice notes could go to a paid provider unnoticed."""
    name = get_settings().stt_provider
    try:
        return _PROVIDERS[name]
    except KeyError:
        raise ValueError(
            f"Unknown STT_PROVIDER={name!r}. Choose from: {sorted(_PROVIDERS)}"
        ) from None
