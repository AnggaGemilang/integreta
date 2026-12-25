from pgvector import Vector

from app.infra.database import get_pool
from app.core.domain.chat import RetrievedChunk


def insert_document(title: str, source_path: str | None, version: str | None) -> int:
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO documents (title, source_path, version) VALUES (%s, %s, %s) RETURNING id",
            (title, source_path, version),
        ).fetchone()
        return row[0]


def insert_chunks(document_id: int, chunks: list[str], embeddings: list[list[float]]) -> None:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO document_chunks (document_id, chunk_index, content, embedding)
                VALUES (%s, %s, %s, %s)
                """,
                [
                    (document_id, idx, content, Vector(embedding))
                    for idx, (content, embedding) in enumerate(zip(chunks, embeddings))
                ],
            )


_DOCUMENT_COLUMNS = ["id", "title", "source_path", "version", "uploaded_at", "chunk_count"]


def list_documents() -> list[dict]:
    pool = get_pool()
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT d.id, d.title, d.source_path, d.version, d.uploaded_at, count(c.id) AS chunk_count
            FROM documents d
            LEFT JOIN document_chunks c ON c.document_id = d.id
            GROUP BY d.id
            ORDER BY d.uploaded_at DESC
            """
        ).fetchall()
        return [dict(zip(_DOCUMENT_COLUMNS, row)) for row in rows]


def get_document(document_id: int) -> dict | None:
    pool = get_pool()
    with pool.connection() as conn:
        row = conn.execute(
            """
            SELECT d.id, d.title, d.source_path, d.version, d.uploaded_at, count(c.id) AS chunk_count
            FROM documents d
            LEFT JOIN document_chunks c ON c.document_id = d.id
            WHERE d.id = %s
            GROUP BY d.id
            """,
            (document_id,),
        ).fetchone()
        return dict(zip(_DOCUMENT_COLUMNS, row)) if row else None


def delete_document(document_id: int) -> bool:
    pool = get_pool()
    with pool.connection() as conn:
        cur = conn.execute("DELETE FROM documents WHERE id = %s", (document_id,))
        return cur.rowcount > 0


def search_similar_chunks(query_embedding: list[float], top_k: int) -> list[RetrievedChunk]:
    """Cosine similarity search via pgvector. Operator <=> adalah cosine DISTANCE,
    so similarity = 1 - distance."""
    pool = get_pool()
    with pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT d.title, c.content, 1 - (c.embedding <=> %s) AS similarity
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            ORDER BY c.embedding <=> %s
            LIMIT %s
            """,
            (Vector(query_embedding), Vector(query_embedding), top_k),
        ).fetchall()
        return [RetrievedChunk(document_title=r[0], content=r[1], similarity=float(r[2])) for r in rows]
