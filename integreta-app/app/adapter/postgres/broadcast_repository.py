"""Blast jobs and their per-recipient outcome, per tenant.

Bound to a tenant at construction - see the note in employee_repository.

Status is tracked per recipient rather than per blast on purpose: a send to 300
numbers where 7 fail has to be able to answer "which seven", or the only
recovery available is to send to all 300 again.
"""

import logging

from app.infra.database import get_pool

logger = logging.getLogger(__name__)

_COLUMNS = [
    "id", "kind", "agent_id", "message", "status", "created_by",
    "created_at", "started_at", "finished_at",
]
_SELECT = ", ".join(_COLUMNS)


def _row(row) -> dict | None:
    return dict(zip(_COLUMNS, row)) if row else None


class BroadcastRepository:
    def __init__(self, tenant_id: int) -> None:
        self._tenant_id = tenant_id

    def create(
        self,
        kind: str,
        recipients: list[str],
        agent_id: int | None = None,
        message: str | None = None,
        created_by: str | None = None,
    ) -> dict:
        """Record the blast and every recipient it is meant for, in one
        transaction.

        Written before a single message goes out, so a worker that dies
        mid-blast leaves a record of who was still pending rather than a blast
        that half happened and left no trace of itself."""
        pool = get_pool()
        with pool.connection() as conn, conn.transaction():
            row = conn.execute(
                f"INSERT INTO broadcasts (tenant_id, kind, agent_id, message, created_by) "
                f"VALUES (%s, %s, %s, %s, %s) RETURNING {_SELECT}",
                (self._tenant_id, kind, agent_id, message, created_by),
            ).fetchone()
            broadcast_id = row[0]
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO broadcast_recipients (broadcast_id, phone_number) "
                    "VALUES (%s, %s) ON CONFLICT DO NOTHING",
                    [(broadcast_id, number) for number in recipients],
                )
        logger.info(
            "Broadcast created | id=%s | kind=%s | recipients=%d",
            broadcast_id, kind, len(recipients),
        )
        return _row(row)

    def get(self, broadcast_id: int) -> dict | None:
        pool = get_pool()
        with pool.connection() as conn:
            record = _row(
                conn.execute(
                    f"SELECT {_SELECT} FROM broadcasts WHERE tenant_id = %s AND id = %s",
                    (self._tenant_id, broadcast_id),
                ).fetchone()
            )
            if record is None:
                return None
            record["counts"] = self._counts(conn, broadcast_id)
            return record

    def list_broadcasts(self, limit: int = 50) -> list[dict]:
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                f"SELECT {_SELECT} FROM broadcasts WHERE tenant_id = %s "
                f"ORDER BY created_at DESC LIMIT %s",
                (self._tenant_id, limit),
            ).fetchall()
            out = []
            for row in rows:
                record = _row(row)
                record["counts"] = self._counts(conn, record["id"])
                out.append(record)
            return out

    def _counts(self, conn, broadcast_id: int) -> dict:
        rows = conn.execute(
            "SELECT status, count(*) FROM broadcast_recipients "
            "WHERE broadcast_id = %s GROUP BY status",
            (broadcast_id,),
        ).fetchall()
        counts = {"pending": 0, "sent": 0, "failed": 0, "skipped": 0}
        for status, total in rows:
            counts[status] = total
        counts["total"] = sum(counts.values())
        return counts

    def recipients(self, broadcast_id: int, status: str | None = None) -> list[dict]:
        extra, params = "", [self._tenant_id, broadcast_id]
        if status:
            extra = " AND r.status = %s"
            params.append(status)
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                f"SELECT r.phone_number, r.status, r.detail, r.sent_at "
                f"FROM broadcast_recipients r "
                f"JOIN broadcasts b ON b.id = r.broadcast_id AND b.tenant_id = %s "
                f"WHERE r.broadcast_id = %s{extra} ORDER BY r.phone_number",
                tuple(params),
            ).fetchall()
        return [
            {"phone_number": r[0], "status": r[1], "detail": r[2], "sent_at": r[3]}
            for r in rows
        ]

    def pending_numbers(self, broadcast_id: int) -> list[str]:
        """Who has not been dealt with yet.

        The worker reads this rather than the list it was handed, so a job that
        is retried after a crash resumes instead of messaging everyone twice."""
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT r.phone_number FROM broadcast_recipients r "
                "JOIN broadcasts b ON b.id = r.broadcast_id AND b.tenant_id = %s "
                "WHERE r.broadcast_id = %s AND r.status = 'pending' "
                "ORDER BY r.phone_number",
                (self._tenant_id, broadcast_id),
            ).fetchall()
        return [r[0] for r in rows]

    def mark_recipient(
        self, broadcast_id: int, phone_number: str, status: str, detail: str | None = None
    ) -> None:
        pool = get_pool()
        with pool.connection() as conn:
            conn.execute(
                "UPDATE broadcast_recipients SET status = %s, detail = %s, "
                "sent_at = CASE WHEN %s = 'sent' THEN now() ELSE sent_at END "
                "WHERE broadcast_id = %s AND phone_number = %s",
                (status, detail, status, broadcast_id, phone_number),
            )

    def mark_running(self, broadcast_id: int) -> None:
        pool = get_pool()
        with pool.connection() as conn:
            conn.execute(
                "UPDATE broadcasts SET status = 'running', started_at = now() "
                "WHERE tenant_id = %s AND id = %s AND status = 'queued'",
                (self._tenant_id, broadcast_id),
            )

    def mark_finished(self, broadcast_id: int, status: str = "done") -> None:
        pool = get_pool()
        with pool.connection() as conn:
            conn.execute(
                "UPDATE broadcasts SET status = %s, finished_at = now() "
                "WHERE tenant_id = %s AND id = %s",
                (status, self._tenant_id, broadcast_id),
            )
