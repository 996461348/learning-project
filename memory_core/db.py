import re

import psycopg2
from psycopg2.extensions import connection as PgConnection

from memory_core.config import EMBED_DIM, PG_CONN


def get_connection() -> PgConnection:
    return psycopg2.connect(PG_CONN)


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
            # pgvector's HNSW opclass supports up to 2000 dimensions for vector.
            # 4096-dim API models still work with exact scan (`ORDER BY <=>`),
            # just without this approximate index.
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
