"""Queries that exist only for reporting.

Kept apart from the everyday repositories because their shape really is
different: everything here is already joined with the employee name and ordered
for a human reader, not for the conversation flow. Folding them into the
everyday queries would make the path run on every message carry a join it does
not need.
"""

from app.infra.database import get_pool


def _rows(sql: str, params: tuple, kolom: list[str]) -> list[dict]:
    pool = get_pool()
    with pool.connection() as conn:
        return [dict(zip(kolom, r)) for r in conn.execute(sql, params).fetchall()]


_SESSION_COLUMNS = [
    "session_id", "whatsapp", "employee_id", "name", "started_at", "ended_at",
    "duration_seconds", "question_count", "ended_by", "status", "is_test",
]


def hr_sessions_for_export(limit: int) -> list[dict]:
    return _rows(
        """
        SELECT s.session_id, s.whatsapp, s.employee_id, r.name,
               s.started_at, s.ended_at,
               -- A running session still gets a sensible duration: measured
               -- to its last activity rather than left blank.
               EXTRACT(EPOCH FROM (
                   COALESCE(s.ended_at, s.last_activity_at) - s.started_at
               ))::INTEGER,
               s.question_count, s.ended_by, s.status, s.is_test
        FROM hr_sessions s
        LEFT JOIN registered_numbers r ON r.phone_number = s.whatsapp
        ORDER BY s.started_at DESC
        LIMIT %s
        """,
        (limit,),
        _SESSION_COLUMNS,
    )


_QUESTION_COLUMNS = [
    "id", "session_id", "sender_id", "name", "created_at", "question", "answer",
    "outcome", "escalated", "top_similarity", "model_used", "prompt_tokens",
    "completion_tokens", "reasoning_tokens",
]


def hr_questions_for_export(limit: int) -> list[dict]:
    return _rows(
        """
        SELECT l.id, l.session_id, l.sender_id, r.name, l.created_at,
               l.question, l.answer, l.outcome, l.escalated, l.top_similarity,
               l.model_used, l.prompt_tokens, l.completion_tokens, l.reasoning_tokens
        FROM conversation_logs l
        LEFT JOIN registered_numbers r ON r.phone_number = l.sender_id
        ORDER BY l.created_at DESC
        LIMIT %s
        """,
        (limit,),
        _QUESTION_COLUMNS,
    )


_LESSON_COLUMNS = [
    "attempt_id", "whatsapp", "employee_id", "name", "lesson_id", "day", "status",
    "started_at", "completed_at", "current_step", "answers", "is_test",
]


def lesson_attempts_for_export(limit: int) -> list[dict]:
    return _rows(
        """
        SELECT a.attempt_id, a.whatsapp, a.employee_id, r.name, a.lesson_id, a.day,
               a.status, a.started_at, a.completed_at, a.current_step, a.answers, a.is_test
        FROM lesson_attempts a
        LEFT JOIN registered_numbers r ON r.phone_number = a.whatsapp
        ORDER BY a.started_at DESC
        LIMIT %s
        """,
        (limit,),
        _LESSON_COLUMNS,
    )
