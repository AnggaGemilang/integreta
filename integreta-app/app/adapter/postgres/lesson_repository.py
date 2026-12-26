import json
import logging
import secrets
from datetime import datetime, timezone

from app.infra.database import get_pool

logger = logging.getLogger(__name__)

_COLUMNS = [
    "attempt_id", "whatsapp", "employee_id", "lesson_id", "day",
    "current_step", "answers", "retry_count", "started_at", "completed_at",
    "last_updated", "status", "is_test",
]
_SELECT = ", ".join(_COLUMNS)


def new_attempt_id(lesson_id: str) -> str:
    """An attempt id that is both unique and readable in a report.

    The format follows the old system (L01-<time>-<random>) so historic and new
    data look alike in the same report."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"{lesson_id}-{stamp}-{secrets.token_hex(4)}"


def _baris(row) -> dict | None:
    return dict(zip(_COLUMNS, row)) if row else None


def get_open_attempt(whatsapp: str, lesson_id: str | None = None) -> dict | None:
    """The attempt still running for this number.

    Called on EVERY incoming message to work out the mode, so it has to be
    cheap - hence the partial index on status='in_progress'."""
    pool = get_pool()
    with pool.connection() as conn:
        if lesson_id:
            row = conn.execute(
                f"SELECT {_SELECT} FROM lesson_attempts "
                f"WHERE whatsapp = %s AND lesson_id = %s AND status = 'in_progress'",
                (whatsapp, lesson_id),
            ).fetchone()
        else:
            # No ORDER BY tiebreak: since 008 the partial unique index allows a
            # number at most one open attempt, so there is nothing to choose
            # between.
            row = conn.execute(
                f"SELECT {_SELECT} FROM lesson_attempts "
                f"WHERE whatsapp = %s AND status = 'in_progress'",
                (whatsapp,),
            ).fetchone()
        return _baris(row)


def start_attempt(
    whatsapp: str,
    lesson_id: str,
    first_step: str,
    employee_id: str | None = None,
    day: int | None = None,
    is_test: bool = False,
) -> dict:
    """Start a new attempt, abandoning whatever this number had open.

    A participant typing MULAI again mid-way means they want to start over. The
    old attempt is marked 'abandoned' rather than deleted, so the report still
    shows how many restarted and which step they stopped at.

    Every open attempt is abandoned, not only one at the same lesson: a number
    holds at most one open attempt (the partial unique index from 008), because
    "which flow is this participant in" decided by a last_updated tiebreak is
    not a rule anyone can reason about."""
    pool = get_pool()
    with pool.connection() as conn, conn.transaction():
        conn.execute(
            "UPDATE lesson_attempts SET status = 'abandoned', current_step = NULL, "
            "last_updated = now() "
            "WHERE whatsapp = %s AND status = 'in_progress'",
            (whatsapp,),
        )
        row = conn.execute(
            f"""
            INSERT INTO lesson_attempts
                (attempt_id, whatsapp, employee_id, lesson_id, day, current_step, is_test)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING {_SELECT}
            """,
            (new_attempt_id(lesson_id), whatsapp, employee_id, lesson_id, day, first_step, is_test),
        ).fetchone()
    logger.info("Lesson attempt started | id=%s | lesson=%s", row[0], lesson_id)
    return _baris(row)


def save_progress(
    attempt_id: str,
    current_step: str,
    answers: dict,
    retry_count: int = 0,
) -> None:
    """Store the position, the answers and the retry count.

    All three are written together because they are one state: where the
    participant stands at this step. Storing only part of it lets the retry
    limit lose count."""
    pool = get_pool()
    with pool.connection() as conn:
        conn.execute(
            "UPDATE lesson_attempts SET current_step = %s, answers = %s, "
            "retry_count = %s, last_updated = now() "
            "WHERE attempt_id = %s AND status = 'in_progress'",
            (current_step, json.dumps(answers), retry_count, attempt_id),
        )


def complete_attempt(attempt_id: str, answers: dict) -> dict | None:
    """Mark it finished. Idempotent - a second call changes nothing, because
    the condition requires the status to still be 'in_progress'."""
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"""
            UPDATE lesson_attempts
            SET status = 'completed', current_step = NULL, completed_at = now(),
                answers = %s, last_updated = now()
            WHERE attempt_id = %s AND status = 'in_progress'
            RETURNING {_SELECT}
            """,
            (json.dumps(answers), attempt_id),
        ).fetchone()
    if row:
        logger.info("Lesson attempt completed | id=%s", attempt_id)
    return _baris(row)


def list_attempts(lesson_id: str | None = None, include_test: bool = False, limit: int = 50) -> list[dict]:
    pool = get_pool()
    syarat, params = [], []
    if lesson_id:
        syarat.append("lesson_id = %s")
        params.append(lesson_id)
    if not include_test:
        syarat.append("is_test = FALSE")
    where = f"WHERE {' AND '.join(syarat)}" if syarat else ""
    with pool.connection() as conn:
        rows = conn.execute(
            f"SELECT {_SELECT} FROM lesson_attempts {where} ORDER BY started_at DESC LIMIT %s",
            (*params, limit),
        ).fetchall()
        return [_baris(r) for r in rows]
