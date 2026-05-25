import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory_core.db import ensure_schema, get_connection


def main() -> None:
    conn = get_connection()
    try:
        ensure_schema(conn)
        print("Schema ready: technical_docs")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
