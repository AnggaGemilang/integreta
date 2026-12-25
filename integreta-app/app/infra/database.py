from functools import lru_cache

from pgvector.psycopg import register_vector
from psycopg_pool import ConnectionPool

from app.infra.config import get_settings


def _configure(conn) -> None:
    register_vector(conn)


@lru_cache
def get_pool() -> ConnectionPool:
    settings = get_settings()
    pool = ConnectionPool(
        conninfo=settings.postgres_dsn,
        min_size=1,
        max_size=10,
        configure=_configure,
    )
    pool.wait()
    return pool
