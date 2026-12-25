import json

from app.infra.database import get_pool
from app.core.domain.chat import LlmUsage, RetrievedChunk


def insert_conversation_log(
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
                (sender_id, question, answer, escalated, top_similarity, matched_chunks,
                 model_used, prompt_tokens, completion_tokens, reasoning_tokens,
                 session_id, outcome)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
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


_LOG_COLUMNS = [
    "id", "sender_id", "session_id", "question", "answer", "escalated", "outcome",
    "top_similarity", "model_used", "prompt_tokens", "completion_tokens",
    "reasoning_tokens", "created_at",
]

_SELECT_COLUMNS = (
    "id, sender_id, session_id, question, answer, escalated, outcome, top_similarity, "
    "model_used, prompt_tokens, completion_tokens, reasoning_tokens, created_at"
)


def list_conversation_logs(sender_id: str | None, limit: int, offset: int) -> list[dict]:
    pool = get_pool()
    with pool.connection() as conn:
        if sender_id:
            rows = conn.execute(
                f"""
                SELECT {_SELECT_COLUMNS}
                FROM conversation_logs WHERE sender_id = %s
                ORDER BY created_at DESC LIMIT %s OFFSET %s
                """,
                (sender_id, limit, offset),
            ).fetchall()
        else:
            rows = conn.execute(
                f"""
                SELECT {_SELECT_COLUMNS}
                FROM conversation_logs
                ORDER BY created_at DESC LIMIT %s OFFSET %s
                """,
                (limit, offset),
            ).fetchall()
        return [dict(zip(_LOG_COLUMNS, row)) for row in rows]


def count_conversation_logs(sender_id: str | None) -> int:
    """How many rows match the filter in total, ignoring limit/offset.

    The dashboard needs it to show the page count."""
    pool = get_pool()
    with pool.connection() as conn:
        if sender_id:
            row = conn.execute(
                "SELECT count(*) FROM conversation_logs WHERE sender_id = %s", (sender_id,)
            ).fetchone()
        else:
            row = conn.execute("SELECT count(*) FROM conversation_logs").fetchone()
        return row[0]


def get_conversation_log(log_id: int) -> dict | None:
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            f"""
            SELECT {_SELECT_COLUMNS}
            FROM conversation_logs WHERE id = %s
            """,
            (log_id,),
        ).fetchone()
        return dict(zip(_LOG_COLUMNS, row)) if row else None
