"""The record of HR sessions in Postgres.

The session actually in progress lives in Redis - that is what every incoming
message reads. This table is its durable trace: when it started, when and why
it ended, how many questions it held. The two do not compete: Redis runs the
conversation, Postgres remembers it.
"""

import logging
import secrets
from datetime import datetime, timezone

from app.infra.database import get_pool

logger = logging.getLogger(__name__)

_COLUMNS = [
    "session_id", "whatsapp", "employee_id", "started_at", "last_activity_at",
    "ended_at", "ended_by", "question_count", "status", "is_test",
]
_SELECT = ", ".join(_COLUMNS)


def new_session_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"HR-{stamp}-{secrets.token_hex(4)}"


def _baris(row) -> dict | None:
    return dict(zip(_COLUMNS, row)) if row else None


def start_hr_session(
    whatsapp: str,
    employee_id: str | None = None,
    is_test: bool = False,
) -> dict:
    """Record a new session, closing any leftover one for this number.

    An older session still open here must already have expired in Redis - if it
    had not, the new session would never have been started. So it is closed as
    'expired' rather than left hanging. Without this, the unique index on open
    sessions would refuse the second one and the participant could not ask
    anything again."""
    pool = get_pool()
    with pool.connection() as conn, conn.transaction():
        stale = conn.execute(
            "UPDATE hr_sessions SET status = 'ended', ended_at = last_activity_at, "
            "ended_by = 'expired' WHERE whatsapp = %s AND status = 'active'",
            (whatsapp,),
        ).rowcount
        row = conn.execute(
            f"""
            INSERT INTO hr_sessions (session_id, whatsapp, employee_id, is_test)
            VALUES (%s, %s, %s, %s)
            RETURNING {_SELECT}
            """,
            (new_session_id(), whatsapp, employee_id, is_test),
        ).fetchone()
    if stale:
        logger.info("Stale HR session closed as expired | number=%s | count=%d", whatsapp, stale)
    logger.info("HR session recorded | id=%s | number=%s", row[0], whatsapp)
    return _baris(row)


def get_open_hr_session(whatsapp: str) -> dict | None:
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"SELECT {_SELECT} FROM hr_sessions WHERE whatsapp = %s AND status = 'active'",
            (whatsapp,),
        ).fetchone()
        return _baris(row)


def record_question(whatsapp: str) -> str | None:
    """Raise the question count and refresh the activity timestamp.

    Returns the session id so the caller can link the question row to this
    session - one query rather than read-then-update. None means there is no
    open session; the question is still recorded, just without a link."""
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE hr_sessions SET question_count = question_count + 1, "
            "last_activity_at = now() WHERE whatsapp = %s AND status = 'active' "
            "RETURNING session_id",
            (whatsapp,),
        ).fetchone()
        return row[0] if row else None


def end_hr_session(whatsapp: str, ended_by: str) -> dict | None:
    """Close this number's open session. Idempotent - a second call returns
    None, because the condition requires the status to still be 'active'."""
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE hr_sessions
            SET status = 'ended', ended_at = now(), ended_by = %s, last_activity_at = now()
            WHERE whatsapp = %s AND status = 'active'
            RETURNING {_SELECT}
            """,
            (ended_by, whatsapp),
        ).fetchone()
    if row:
        logger.info("HR session closed | id=%s | reason=%s", row[0], ended_by)
    return _baris(row)


def close_stale_hr_sessions(ttl_seconds: int) -> int:
    """Close sessions that were left alone until Redis expired them.

    Redis deletes the key without telling anyone, so without this sweep the
    session rows hang on as 'active' forever and the duration column in the
    report means nothing. Run before an export, and safe to repeat."""
    pool = get_pool()
    with pool.connection() as conn:
        closed = conn.execute(
            "UPDATE hr_sessions SET status = 'ended', ended_at = last_activity_at, "
            "ended_by = 'expired' "
            "WHERE status = 'active' AND last_activity_at < now() - make_interval(secs => %s)",
            (ttl_seconds,),
        ).rowcount
    if closed:
        logger.info("Stale HR sessions closed | count=%d", closed)
    return closed


def list_hr_sessions(limit: int = 1000) -> list[dict]:
    pool = get_pool()
    with pool.connection() as conn:
        rows = conn.execute(
            f"SELECT {_SELECT} FROM hr_sessions ORDER BY started_at DESC LIMIT %s",
            (limit,),
        ).fetchall()
        return [_baris(r) for r in rows]
