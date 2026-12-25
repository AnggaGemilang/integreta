from functools import lru_cache

from redis import Redis

from app.infra.config import get_settings


@lru_cache
def get_redis_sync() -> Redis:
    """The connection for our own data: sessions, held transcripts, and so on.

    Replies are decoded to str so callers never deal with bytes. Redis
    operations are fast enough to call straight from an async route without
    slowing down the webhook ACK."""
    settings = get_settings()
    return Redis.from_url(settings.redis_url, decode_responses=True)


@lru_cache
def get_redis_raw() -> Redis:
    """The connection WITHOUT decoding, for RQ.

    RQ stores job payloads as pickles - binary bytes that are not UTF-8. Read
    through a decode_responses=True connection, that fails with a
    UnicodeDecodeError. Writing (enqueue) happens to still work, so the mistake
    is not felt immediately - it only explodes when something reads a job's
    status. Hence RQ gets a connection of its own."""
    settings = get_settings()
    return Redis.from_url(settings.redis_url)
