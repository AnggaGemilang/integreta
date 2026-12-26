"""Documents, their chunks, and the similarity search over them, per tenant.

Bound to a tenant at construction - see the note in employee_repository.

document_chunks carries its own tenant_id even though it could be reached
through documents. That is deliberate: see search_similar_chunks.
"""

from collections.abc import Sequence

from pgvector import Vector

from app.core.domain.chat import RetrievedChunk
from app.infra.database import get_pool

_DOCUMENT_COLUMNS = ["id", "title", "source_path", "version", "uploaded_at", "chunk_count"]


class VectorRepository:
    def __init__(self, tenant_id: int) -> None:
        self._tenant_id = tenant_id

    def insert_document(self, title: str, source_path: str | None, version: str | None) -> int:
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                "INSERT INTO documents (tenant_id, title, source_path, version) "
                "VALUES (%s, %s, %s, %s) RETURNING id",
                (self._tenant_id, title, source_path, version),
            ).fetchone()
            return row[0]

    def insert_chunks(
        self, document_id: int, chunks: list[str], embeddings: list[list[float]]
    ) -> None:
        pool = get_pool()
        with pool.connection() as conn:
            with conn.cursor() as cur:
                # The composite foreign key (tenant_id, document_id) means a
                # chunk cannot be filed under one tenant while its document
                # belongs to another: the denormalised column is kept honest by
                # the database rather than by everyone remembering.
                cur.executemany(
                    """
                    INSERT INTO document_chunks
                        (tenant_id, document_id, chunk_index, content, embedding)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    [
                        (self._tenant_id, document_id, idx, content, Vector(embedding))
                        for idx, (content, embedding) in enumerate(zip(chunks, embeddings))
                    ],
                )

    def list_documents(self) -> list[dict]:
        """Every document, with how many chunks it holds and which agents use it.

        The agent names are gathered in the same query rather than one lookup
        per row: the documents page needs them for every row, and asking
        separately would turn one screen into N round trips."""
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                """
                SELECT d.id, d.title, d.source_path, d.version, d.uploaded_at,
                       count(DISTINCT c.id) AS chunk_count,
                       coalesce(
                           array_agg(DISTINCT a.name) FILTER (WHERE a.name IS NOT NULL),
                           '{}'
                       ) AS used_by
                FROM documents d
                LEFT JOIN document_chunks c
                       ON c.document_id = d.id AND c.tenant_id = d.tenant_id
                LEFT JOIN agent_documents ad
                       ON ad.document_id = d.id AND ad.tenant_id = d.tenant_id
                LEFT JOIN agents a ON a.id = ad.agent_id
                WHERE d.tenant_id = %s
                GROUP BY d.id
                ORDER BY d.uploaded_at DESC
                """,
                (self._tenant_id,),
            ).fetchall()
            return [dict(zip([*_DOCUMENT_COLUMNS, "used_by"], row)) for row in rows]

    def get_document(self, document_id: int) -> dict | None:
        pool = get_pool()
        with pool.connection() as conn:
            row = conn.execute(
                """
                SELECT d.id, d.title, d.source_path, d.version, d.uploaded_at,
                       count(c.id) AS chunk_count
                FROM documents d
                LEFT JOIN document_chunks c
                       ON c.document_id = d.id AND c.tenant_id = d.tenant_id
                WHERE d.tenant_id = %s AND d.id = %s
                GROUP BY d.id
                """,
                (self._tenant_id, document_id),
            ).fetchone()
            return dict(zip(_DOCUMENT_COLUMNS, row)) if row else None

    def delete_document(self, document_id: int) -> bool:
        pool = get_pool()
        with pool.connection() as conn:
            cur = conn.execute(
                "DELETE FROM documents WHERE tenant_id = %s AND id = %s",
                (self._tenant_id, document_id),
            )
            return cur.rowcount > 0

    def documents_in_use(self, document_id: int) -> list[str]:
        """Which agents draw on this document. Used to warn before deleting."""
        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                "SELECT a.name FROM agent_documents ad "
                "JOIN agents a ON a.id = ad.agent_id "
                "WHERE ad.tenant_id = %s AND ad.document_id = %s ORDER BY a.name",
                (self._tenant_id, document_id),
            ).fetchall()
        return [r[0] for r in rows]

    def search_similar_chunks(
        self,
        query_embedding: list[float],
        top_k: int,
        document_ids: Sequence[int] = (),
    ) -> list[RetrievedChunk]:
        """Cosine similarity search via pgvector. Operator <=> adalah cosine
        DISTANCE, so similarity = 1 - distance.

        The tenant filter sits on c.tenant_id, NOT on d.tenant_id, and that
        choice is the whole reason document_chunks carries a tenant_id of its
        own. The HNSW index lives on document_chunks; a predicate on documents
        can only be applied after the index scan has already chosen its
        candidates, so the result would silently come back short of top_k -
        and guardrail.should_escalate reads chunks[0].similarity off whatever
        survives. A bot that quietly forgot half the handbook is a far worse
        failure than a slow query.

        Today one global HNSW index serves every tenant, which is correct while
        there is one tenant: the filter matches every row, so nothing can be
        over-filtered. When a second tenant arrives, replace it with one partial
        index per tenant (WHERE tenant_id = N). At that point this parameter has
        to become an interpolated literal - the planner cannot prove that a bind
        parameter implies the partial index's predicate, and would ignore it."""
        # An empty list means "every document", so the clause is added only
        # when there is a real restriction. Writing it as `IN ()` would be a
        # syntax error, and `IN (NULL)` would silently match nothing - an agent
        # that answers "not found in the documents" to everything, with no
        # error anywhere to explain why.
        scope, params = "", [Vector(query_embedding), self._tenant_id]
        if document_ids:
            scope = " AND c.document_id = ANY(%s)"
            params.append(list(document_ids))
        params += [Vector(query_embedding), top_k]

        pool = get_pool()
        with pool.connection() as conn:
            rows = conn.execute(
                f"""
                SELECT d.title, c.content, 1 - (c.embedding <=> %s) AS similarity
                FROM document_chunks c
                JOIN documents d ON d.id = c.document_id AND d.tenant_id = c.tenant_id
                WHERE c.tenant_id = %s{scope}
                ORDER BY c.embedding <=> %s
                LIMIT %s
                """,
                tuple(params),
            ).fetchall()
            return [
                RetrievedChunk(document_title=r[0], content=r[1], similarity=float(r[2]))
                for r in rows
            ]
