"""The live conversation session in Redis, per tenant.

Keys are namespaced by tenant: `t<id>:session:<number>`. Before that they were
the bare phone number, which is exactly the kind of collision that does not
announce itself - two clients who both employ the same contractor would have
shared one conversation history, and one of them would have seen the other's
questions quoted back as context.

TTL and history length arrive from the tenant row rather than from .env, so a
client whose people need a longer-lived session gets one without a redeploy.

Upgrade note: sessions written before 009 keep their old unprefixed keys and
are no longer found. They expire on their own within the TTL; the visible
effect is that someone mid-conversation at upgrade time gets greeted once more.
"""

import json
import logging

from app.core.domain.chat import ChatTurn, SessionData
from app.infra.redis_client import get_redis_sync

logger = logging.getLogger(__name__)

# A transcript awaiting confirmation must not inherit the 30-minute session
# TTL - if the user has not confirmed within a few minutes, the moment is gone.
_PENDING_TTL_SECONDS = 600


class SessionRepository:
    def __init__(
        self,
        tenant_id: int,
        session_ttl_seconds: int = 1800,
        max_history_turns: int = 4,
    ) -> None:
        self._ttl = session_ttl_seconds
        self._max_history_turns = max_history_turns
        self._prefix = f"t{tenant_id}:session:"
        self._pending_prefix = f"t{tenant_id}:pending-transcript:"

    def _key(self, sender_id: str) -> str:
        return f"{self._prefix}{sender_id}"

    def _pending_key(self, sender_id: str) -> str:
        return f"{self._pending_prefix}{sender_id}"

    def session_exists(self, sender_id: str) -> bool:
        """True when an active session exists for this sender (the Redis key has
        not expired). It tells the worker whether this message should be greeted
        first (first contact, or the session ran out) or processed straight away
        as a RAG question."""
        return get_redis_sync().exists(self._key(sender_id)) == 1

    def start_session(self, sender_id: str, agent_slug: str | None = None) -> None:
        """Start a new, empty session for one agent.

        Called at greeting time rather than when a question is answered, so the
        TTL clock starts at the first message rather than at the first RAG
        answer.

        The agent travels in the session value because this is what routing
        actually reads on every message - the hr_sessions row in Postgres is
        the durable trace, never consulted to decide where a participant is.
        Without it two rag agents would be indistinguishable at runtime."""
        get_redis_sync().set(
            self._key(sender_id),
            json.dumps({"history": [], "agent": agent_slug}),
            ex=self._ttl,
        )
        logger.info(
            "New session started | sender=%s | agent=%s | ttl=%ds",
            sender_id, agent_slug, self._ttl,
        )

    def active_agent(self, sender_id: str) -> str | None:
        """The slug of the rag agent this number is in, or None.

        None also covers a session written before agents existed: it expires
        within the TTL, and the visible effect is one extra greeting."""
        raw = get_redis_sync().get(self._key(sender_id))
        if raw is None:
            return None
        try:
            return json.loads(raw).get("agent")
        except (TypeError, ValueError):
            return None

    def get_session(self, sender_id: str) -> SessionData:
        raw = get_redis_sync().get(self._key(sender_id))
        if raw is None:
            logger.trace("Session not found (new or expired) | sender=%s", sender_id)
            return SessionData(sender_id=sender_id, history=[])
        data = json.loads(raw)
        return SessionData(
            sender_id=sender_id,
            history=[ChatTurn(**t) for t in data.get("history", [])],
        )

    def append_turn(self, sender_id: str, user_text: str, bot_text: str) -> None:
        session = self.get_session(sender_id)
        session.history.append(ChatTurn(role="user", text=user_text))
        session.history.append(ChatTurn(role="bot", text=bot_text))
        # Cap the stored history so the context sent to the LLM cannot balloon.
        session.history = session.history[-(self._max_history_turns * 2):]
        get_redis_sync().set(
            self._key(sender_id),
            json.dumps({
                "history": [t.model_dump() for t in session.history],
                # Carried through every write: losing it mid-conversation would
                # drop the participant out of their agent without a word.
                "agent": self.active_agent(sender_id),
            }),
            ex=self._ttl,
        )
        logger.trace(
            "Session stored | sender=%s | ttl=%ds | turns=%d",
            sender_id, self._ttl, len(session.history),
        )

    def save_pending_transcript(self, sender_id: str, text: str) -> None:
        """Store a voice-note transcript awaiting a KIRIM confirmation."""
        get_redis_sync().set(self._pending_key(sender_id), text, ex=_PENDING_TTL_SECONDS)
        logger.info(
            "Transcript awaiting confirmation | sender=%s | ttl=%ds",
            sender_id, _PENDING_TTL_SECONDS,
        )

    def get_pending_transcript(self, sender_id: str) -> str | None:
        raw = get_redis_sync().get(self._pending_key(sender_id))
        if raw is None:
            return None
        return raw.decode() if isinstance(raw, bytes) else raw

    def pop_pending_transcript(self, sender_id: str) -> str | None:
        """Read and delete in one go. A transcript may only be submitted once -
        otherwise a repeated KIRIM would process the same question again and
        again."""
        text = self.get_pending_transcript(sender_id)
        self.clear_pending_transcript(sender_id)
        return text

    def clear_pending_transcript(self, sender_id: str) -> None:
        get_redis_sync().delete(self._pending_key(sender_id))

    def list_sessions(self) -> list[dict]:
        """The sessions still alive in Redis, for this tenant only.

        Uses SCAN rather than KEYS - KEYS blocks Redis for the whole iteration,
        and in production with many keys that would hold up the entire message
        queue. The match pattern and the slice below both derive from the same
        instance prefix, so they cannot drift apart."""
        redis_client = get_redis_sync()
        sessions: list[dict] = []
        for key in redis_client.scan_iter(match=f"{self._prefix}*", count=100):
            name = key.decode() if isinstance(key, bytes) else key
            sender_id = name[len(self._prefix):]
            ttl = redis_client.ttl(name)
            raw = redis_client.get(name)
            try:
                history = json.loads(raw).get("history", []) if raw else []
            except (TypeError, ValueError):
                # Corrupt contents must not take the whole list down - the
                # session is still listed so an admin can close it.
                history = []
            sessions.append({
                "sender_id": sender_id,
                "turn_count": len(history),
                "ttl_seconds": max(ttl, 0),
            })
        sessions.sort(key=lambda s: s["sender_id"])
        return sessions

    def delete_session(self, sender_id: str) -> None:
        get_redis_sync().delete(self._key(sender_id))
        logger.info("Session deleted | sender=%s", sender_id)
