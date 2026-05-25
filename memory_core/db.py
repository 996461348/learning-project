import logging
import re
from contextlib import contextmanager
from typing import Generator

import psycopg2
from psycopg2 import pool
from psycopg2.extensions import connection as PgConnection

from memory_core.config import EMBED_DIM, PG_CONN, PG_CONNECT_TIMEOUT

logger = logging.getLogger(__name__)

_pool: pool.ThreadedConnectionPool | None = None


class _PooledConnection:
    """Wrap pooled connection so conn.close() returns to pool."""

    __slots__ = ("_conn", "_pool", "_returned")

    def __init__(self, conn: PgConnection, pool_ref: pool.ThreadedConnectionPool) -> None:
        self._conn = conn
        self._pool = pool_ref
        self._returned = False

    def close(self) -> None:
        if not self._returned:
            self._pool.putconn(self._conn)
            self._returned = True

    def __getattr__(self, name: str):
        return getattr(self._conn, name)

    def __enter__(self):
        return self._conn.__enter__()

    def __exit__(self, *args):
        return self._conn.__exit__(*args)


def _get_pool() -> pool.ThreadedConnectionPool:
    global _pool
    if _pool is None:
        _pool = pool.ThreadedConnectionPool(
            minconn=1,
            maxconn=int(__import__("os").environ.get("PG_POOL_SIZE", "8")),
            dsn=PG_CONN,
            connect_timeout=PG_CONNECT_TIMEOUT,
        )
        logger.debug("Postgres connection pool ready")
    return _pool


def get_connection() -> PgConnection:
    raw = _get_pool().getconn()
    return _PooledConnection(raw, _get_pool())  # type: ignore[return-value]


@contextmanager
def db_connection() -> Generator[PgConnection, None, None]:
    conn = get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _split_sql_statements(sql: str) -> list[str]:
    """Split schema file into executable statements (psycopg2 runs one per execute)."""
    parts = re.split(r";\s*\n", sql.strip())
    return [p.strip() for p in parts if p.strip() and not p.strip().startswith("--")]


def ensure_schema(conn: PgConnection | None = None) -> None:
    from pathlib import Path

    schema_path = Path(__file__).parent / "schema.sql"
    own = conn is None
    if own:
        conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM information_schema.tables WHERE table_name = 'technical_docs'"
            )
            if cur.fetchone():
                from memory_core.summaries import ensure_topic_summaries_table

                ensure_topic_summaries_table(conn)
                return
        schema_sql = schema_path.read_text(encoding="utf-8").replace(
            "{{EMBED_DIM}}", str(EMBED_DIM)
        )
        for stmt in _split_sql_statements(schema_sql):
            if EMBED_DIM > 2000 and "technical_docs_embedding_idx" in stmt:
                continue
            with conn.cursor() as cur:
                cur.execute(stmt)
        conn.commit()
        from memory_core.summaries import ensure_topic_summaries_table

        ensure_topic_summaries_table(conn)
    except Exception:
        conn.rollback()
        raise
    finally:
        if own and conn:
            conn.close()


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.closeall()
        _pool = None
