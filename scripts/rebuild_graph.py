"""Rebuild Neo4j graph from all technical_docs in Postgres."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory_core.db import get_connection
from memory_core.graph.client import neo4j_available
from memory_core.graph.sync import sync_memory_to_graph


def rebuild_all() -> int:
    if not neo4j_available():
        print("Neo4j unavailable")
        return 1

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, metadata FROM technical_docs ORDER BY id")
            rows = cur.fetchall()
    finally:
        conn.close()

    ok, err = 0, 0
    for row_id, meta in rows:
        metadata = meta if isinstance(meta, dict) else json.loads(meta)
        result = sync_memory_to_graph(int(row_id), metadata)
        if result.get("status") == "success":
            ok += 1
        else:
            err += 1
            print(f"  skip id={row_id}: {result}")

    print(f"Graph rebuild: {ok} synced, {err} skipped/failed, {len(rows)} total")
    return 0 if err == 0 else 1


def main() -> int:
    return rebuild_all()


if __name__ == "__main__":
    sys.exit(main())
