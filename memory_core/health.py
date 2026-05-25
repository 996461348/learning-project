from typing import Any, Dict

from memory_core.config import EMBEDDER_MODE, EMBED_DIM, PG_CONN
from memory_core.db import get_connection
from memory_core.embedder import embed_text


def check_health() -> Dict[str, Any]:
    status: Dict[str, Any] = {
        "postgres": {"ok": False, "doc_count": 0},
        "embedder": {"ok": False, "mode": EMBEDDER_MODE, "expected_dim": EMBED_DIM},
        "overall": "unhealthy",
    }

    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM technical_docs")
            status["postgres"]["doc_count"] = cur.fetchone()[0]
        conn.close()
        status["postgres"]["ok"] = True
    except Exception as e:
        status["postgres"]["error"] = str(e)
        status["postgres"]["hint"] = (
            "Start DB: docker compose -f docker/docker-compose.yml up -d"
        )

    try:
        vec = embed_text("health check probe")
        if vec is not None:
            status["embedder"]["ok"] = True
            status["embedder"]["actual_dim"] = len(vec)
        else:
            status["embedder"]["error"] = "embedding probe returned None"
    except Exception as e:
        status["embedder"]["error"] = str(e)

    if status["postgres"]["ok"] and status["embedder"]["ok"]:
        status["overall"] = "healthy"
    elif status["postgres"]["ok"]:
        status["overall"] = "degraded"

    return status
