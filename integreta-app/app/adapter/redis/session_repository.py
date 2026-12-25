import json
import logging

from app.infra.config import get_settings
from app.infra.redis_client import get_redis_sync
from app.core.domain.chat import ChatTurn, SessionData

logger = logging.getLogger(__name__)

_KEY_PREFIX = "session:"
_PENDING_PREFIX = "pending-transcript:"

# A transcript awaiting confirmation must not inherit the 30-minute session
# TTL - if the user has not confirmed within a few minutes, the moment is gone.
_PENDING_TTL_SECONDS = 600


def _key(sender_id: str) -> str:
    return f"{_KEY_PREFIX}{sender_id}"


def session_exists(sender_id: str) -> bool:
    """True when an active session exists for this sender (the Redis key has
    not expired). It tells the worker whether this message should be greeted
    first (first contact, or the session ran out) or processed straight away as
    a RAG question."""
    redis_client = get_redis_sync()
    return redis_client.exists(_key(sender_id)) == 1


def start_session(sender_id: str) -> None:
    """Start a new, empty session.

    Called at greeting time rather than when a question is answered, so the TTL
    clock starts at the first message rather than at the first RAG answer."""
    settings = get_settings()
    redis_client = get_redis_sync()
    redis_client.set(_key(sender_id), json.dumps({"history": []}), ex=settings.session_ttl_seconds)
    logger.info("New session started | sender=%s | ttl=%ds", sender_id, settings.session_ttl_seconds)


def get_session(sender_id: str) -> SessionData:
    redis_client = get_redis_sync()
    raw = redis_client.get(_key(sender_id))
    if raw is None:
        logger.trace("Session not found (new or expired) | sender=%s", sender_id)
        return SessionData(sender_id=sender_id, history=[])
    data = json.loads(raw)
    return SessionData(sender_id=sender_id, history=[ChatTurn(**t) for t in data.get("history", [])])


def append_turn(sender_id: str, user_text: str, bot_text: str) -> None:
    settings = get_settings()
    redis_client = get_redis_sync()
    session = get_session(sender_id)
    session.history.append(ChatTurn(role="user", text=user_text))
    session.history.append(ChatTurn(role="bot", text=bot_text))
    # Cap the stored history so the context sent to the LLM cannot balloon.
    max_turns = settings.max_history_turns * 2
    session.history = session.history[-max_turns:]
    redis_client.set(
        _key(sender_id),
        json.dumps({"history": [t.model_dump() for t in session.history]}),
        ex=settings.session_ttl_seconds,
    )
    logger.trace("Session stored | sender=%s | ttl=%ds | turns=%d", sender_id, settings.session_ttl_seconds, len(session.history))


def _pending_key(sender_id: str) -> str:
    return f"{_PENDING_PREFIX}{sender_id}"


def save_pending_transcript(sender_id: str, text: str) -> None:
    """Store a voice-note transcript awaiting a KIRIM confirmation."""
    redis_client = get_redis_sync()
    redis_client.set(_pending_key(sender_id), text, ex=_PENDING_TTL_SECONDS)
    logger.info("Transcript awaiting confirmation | sender=%s | ttl=%ds", sender_id, _PENDING_TTL_SECONDS)


def get_pending_transcript(sender_id: str) -> str | None:
    raw = get_redis_sync().get(_pending_key(sender_id))
    if raw is None:
        return None
    return raw.decode() if isinstance(raw, bytes) else raw


def pop_pending_transcript(sender_id: str) -> str | None:
    """Read and delete in one go. A transcript may only be submitted once -
    otherwise a repeated KIRIM would process the same question again and
    again."""
    text = get_pending_transcript(sender_id)
    clear_pending_transcript(sender_id)
    return text


def clear_pending_transcript(sender_id: str) -> None:
    get_redis_sync().delete(_pending_key(sender_id))


def list_sessions() -> list[dict]:
    """The sessions still alive in Redis.

    Uses SCAN rather than KEYS - KEYS blocks Redis for the whole iteration, and
    in production with many keys that would hold up the entire message queue."""
    redis_client = get_redis_sync()
    sessions: list[dict] = []
    for key in redis_client.scan_iter(match=f"{_KEY_PREFIX}*", count=100):
        name = key.decode() if isinstance(key, bytes) else key
        sender_id = name[len(_KEY_PREFIX):]
        ttl = redis_client.ttl(name)
        raw = redis_client.get(name)
        try:
            history = json.loads(raw).get("history", []) if raw else []
        except (TypeError, ValueError):
            # Corrupt contents must not take the whole list down - the session
            # is still listed so an admin can close it.
            history = []
        sessions.append({
            "sender_id": sender_id,
            "turn_count": len(history),
            "ttl_seconds": max(ttl, 0),
        })
    sessions.sort(key=lambda s: s["sender_id"])
    return sessions


def delete_session(sender_id: str) -> None:
    redis_client = get_redis_sync()
    redis_client.delete(_key(sender_id))
    logger.info("Session deleted | sender=%s", sender_id)
