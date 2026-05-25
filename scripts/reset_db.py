import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory_core.db import ensure_schema, get_connection


def main() -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS topic_summaries")
            cur.execute("DROP TABLE IF EXISTS technical_docs")
        conn.commit()
        ensure_schema(conn)
        print("Database reset: technical_docs + topic_summaries recreated")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
