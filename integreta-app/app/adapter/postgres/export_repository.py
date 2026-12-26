"""Queries that exist only for reporting, per tenant.

Kept apart from the everyday repositories because their shape really is
different: everything here is already joined with the employee name and ordered
for a human reader, not for the conversation flow. Folding them into the
everyday queries would make the path run on every message carry a join it does
not need.

Each query carries the tenant term TWICE, and the placement is not interchangeable:

  WHERE <driving table>.tenant_id = %s   filters the rows the report is about
  ON ... AND r.tenant_id = <driving>.tenant_id   keeps the name lookup inside
                                                 the same tenant

Putting the join's tenant term in the WHERE instead would turn the LEFT JOIN
into an inner join, and every session or attempt from a number that was never
registered would vanish from the report. Nothing would fail; the report would
just be shorter, and nobody could tell by looking at it.

The column lists stay at module level because tests/test_report_export.py
imports them.
"""

from app.infra.database import get_pool

_SESSION_COLUMNS = [
    "session_id", "whatsapp", "employee_id", "name", "started_at", "ended_at",
    "duration_seconds", "question_count", "ended_by", "status", "is_test",
]

_QUESTION_COLUMNS = [
    "id", "session_id", "sender_id", "name", "created_at", "question", "answer",
    "outcome", "escalated", "top_similarity", "model_used", "prompt_tokens",
    "completion_tokens", "reasoning_tokens",
]

_LESSON_COLUMNS = [
    "attempt_id", "whatsapp", "employee_id", "name", "lesson_id", "day", "status",
    "started_at", "completed_at", "current_step", "answers", "is_test",
]


class ExportRepository:
    def __init__(self, tenant_id: int) -> None:
        self._tenant_id = tenant_id

    def _rows(self, sql: str, params: tuple, kolom: list[str]) -> list[dict]:
        pool = get_pool()
        with pool.connection() as conn:
            return [dict(zip(kolom, r)) for r in conn.execute(sql, params).fetchall()]

    def hr_sessions_for_export(self, limit: int) -> list[dict]:
        return self._rows(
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
            LEFT JOIN registered_numbers r
                   ON r.phone_number = s.whatsapp AND r.tenant_id = s.tenant_id
            WHERE s.tenant_id = %s
            ORDER BY s.started_at DESC
            LIMIT %s
            """,
            (self._tenant_id, limit),
            _SESSION_COLUMNS,
        )

    def hr_questions_for_export(self, limit: int) -> list[dict]:
        return self._rows(
            """
            SELECT l.id, l.session_id, l.sender_id, r.name, l.created_at,
                   l.question, l.answer, l.outcome, l.escalated, l.top_similarity,
                   l.model_used, l.prompt_tokens, l.completion_tokens, l.reasoning_tokens
            FROM conversation_logs l
            LEFT JOIN registered_numbers r
                   ON r.phone_number = l.sender_id AND r.tenant_id = l.tenant_id
            WHERE l.tenant_id = %s
            ORDER BY l.created_at DESC
            LIMIT %s
            """,
            (self._tenant_id, limit),
            _QUESTION_COLUMNS,
        )

    def lesson_attempts_for_export(self, limit: int) -> list[dict]:
        return self._rows(
            """
            SELECT a.attempt_id, a.whatsapp, a.employee_id, r.name, a.lesson_id, a.day,
                   a.status, a.started_at, a.completed_at, a.current_step, a.answers, a.is_test
            FROM lesson_attempts a
            LEFT JOIN registered_numbers r
                   ON r.phone_number = a.whatsapp AND r.tenant_id = a.tenant_id
            WHERE a.tenant_id = %s
            ORDER BY a.started_at DESC
            LIMIT %s
            """,
            (self._tenant_id, limit),
            _LESSON_COLUMNS,
        )
