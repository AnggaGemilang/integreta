"""Every question and answer, per tenant.

Bound to a tenant at construction - see the note in employee_repository.

get_conversation_log takes a BIGSERIAL id straight from the URL, so its tenant
term is not defence in depth: without it, anyone holding one tenant's admin key
could read another tenant's conversations by counting upwards.
"""

import json

from app.core.domain.chat import LlmUsage, RetrievedChunk
from app.infra.database import get_pool

_LOG_COLUMNS = [
    "id", "sender_id", "session_id", "question", "answer", "escalated", "outcome",
    "top_similarity", "model_used", "prompt_tokens", "completion_tokens",
    "reasoning_tokens", "created_at",
]

_SELECT_COLUMNS = (
    "id, sender_id, session_id, question, answer, escalated, outcome, top_similarity, "
    "model_used, prompt_tokens, completion_tokens, reasoning_tokens, created_at"
)


class LogRepository:
    def __init__(self, tenant_id: int) -> None:
        self._tenant_id = tenant_id

    def insert_conversation_log(
        self,
        sender_id: str,
        question: str,
        answer: str | None,
        escalated: bool,
        top_similarity: float | None,
        matched_chunks: list[RetrievedChunk],
        usage: LlmUsage | None = None,
        hr_session_id: str | None = None,
        outcome: str | None = None,
    ) -> None:
        pool = get_pool()
        with pool.connection() as conn:
            conn.execute(
                """
                INSERT INTO conversation_logs
                    (tenant_id, sender_id, question, answer, escalated, top_similarity,
                     matched_chunks, model_used, prompt_tokens, completion_tokens,
                     reasoning_tokens, session_id, outcome)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    self._tenant_id,
                    sender_id,
                    question,
                    answer,
                    escalated,
                    top_similarity,
                    json.dumps([c.model_dump() for c in matched_chunks]),
                    usage.model if usage else None,
                    usage.prompt_tokens if usage else None,
                    usage.completion_tokens if usage else None,
                    usage.reasoning_tokens if usage else None,
                    hr_session_id,
                    outcome,
                ),
            )

    def _sender_filter(self, sender_id: str | None) -> tuple[str, list]:
        """The optional half of the WHERE clause.

        Only the optional half: `WHERE tenant_id = %s` stays written out in
        each statement. Assembling the whole clause from a list would hide the
        tenant term from a reader skimming the query - and from
        tests/test_tenant_isolation.py, which reads it the same way."""
        if sender_id:
            return " AND sender_id = %s", [self._tenant_id, sender_id]
        return "", [self._tenant_id]

    def list_conversation_logs(self, sender_id: str | None, limit: int, offset: int) -> list[dict]:
        extra, params = self._sender_filter(sender_id)
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT {_SELECT_COLUMNS}
                FROM conversation_logs WHERE tenant_id = %s{extra}
                ORDER BY created_at DESC LIMIT %s OFFSET %s
                """,
                (*params, limit, offset),
            ).fetchall()
            return [dict(zip(_LOG_COLUMNS, row)) for row in rows]

    def count_conversation_logs(self, sender_id: str | None) -> int:
        """How many rows match the filter in total, ignoring limit/offset.

        The dashboard needs it to show the page count."""
        extra, params = self._sender_filter(sender_id)
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                f"SELECT count(*) FROM conversation_logs WHERE tenant_id = %s{extra}",
                tuple(params),
            ).fetchone()
            return row[0]

    def get_conversation_log(self, log_id: int) -> dict | None:
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                f"""
                SELECT {_SELECT_COLUMNS}
                FROM conversation_logs WHERE tenant_id = %s AND id = %s
                """,
                (self._tenant_id, log_id),
            ).fetchone()
            return dict(zip(_LOG_COLUMNS, row)) if row else None
