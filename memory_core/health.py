from typing import Any, Dict

from memory_core.config import (
    EMBEDDER_MODE,
    EMBED_DIM,
    GRAPH_ENABLED,
    GRAPH_SEARCH_ENABLED,
    NEO4J_URI,
    PG_HOST,
    RERANK_ENABLED,
    TEAM_EMBED_PROFILE,
)
from memory_core.db import get_connection
from memory_core.embedder import embed_text


def check_health() -> Dict[str, Any]:
    status: Dict[str, Any] = {
        "postgres": {"ok": False, "doc_count": 0, "host": PG_HOST},
        "embedder": {
            "ok": False,
            "mode": EMBEDDER_MODE,
            "expected_dim": EMBED_DIM,
            "team_profile": TEAM_EMBED_PROFILE,
        },
        "rerank": {"enabled": RERANK_ENABLED},
        "neo4j": {
            "enabled": GRAPH_ENABLED,
            "search_merge": GRAPH_SEARCH_ENABLED,
            "uri": NEO4J_URI,
            "ok": False,
        },
        "overall": "unhealthy",
        "hints": [],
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
        status["hints"].append(
            "启动数据库: docker compose -f docker/docker-compose.yml up -d"
        )
        status["hints"].append("初始化: python scripts/init_db.py")

    try:
        vec = embed_text("health check probe")
        if vec is not None:
            status["embedder"]["ok"] = True
            status["embedder"]["actual_dim"] = len(vec)
        else:
            status["embedder"]["error"] = "embedding probe returned None"
            if EMBEDDER_MODE == "local":
                status["hints"].append(
                    "本地模型首次会下载 fastembed，请检查网络或改用 EMBEDDER_MODE=hash 做烟雾测试"
                )
            elif EMBEDDER_MODE == "api":
                status["hints"].append("请设置 EMBED_API_KEY")
    except Exception as e:
        status["embedder"]["error"] = str(e)

    if EMBEDDER_MODE == "hash":
        status["hints"].append(
            "EMBEDDER_MODE=hash 仅用于链路验证，本机团队生产检索请用 local 或 api"
        )

    if GRAPH_ENABLED:
        try:
            from memory_core.graph.client import neo4j_available

            if neo4j_available():
                from memory_core.graph.client import get_driver

                with get_driver().session() as session:
                    cnt = session.run(
                        "MATCH (m:Memory) RETURN count(m) AS c"
                    ).single()
                    status["neo4j"]["ok"] = True
                    status["neo4j"]["memory_nodes"] = int(cnt["c"]) if cnt else 0
            else:
                status["neo4j"]["error"] = "unreachable"
                status["hints"].append(
                    "Neo4j: docker compose up -d && python scripts/init_neo4j.py"
                )
        except Exception as e:
            status["neo4j"]["error"] = str(e)

    if status["postgres"]["ok"] and status["embedder"]["ok"]:
        status["overall"] = "healthy"
    elif status["postgres"]["ok"]:
        status["overall"] = "degraded"

    return status
