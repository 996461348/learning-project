import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict

from memory_core.db import get_connection
from memory_core.embedder import embed_text, vector_to_pg
from memory_core.exceptions import EmbeddingError
from memory_core.config import CONSOLIDATE_MIN_MEMORIES
from memory_core.metadata_util import collect_warnings, parse_metadata
from memory_core.summaries import count_memories_for_topic

logger = logging.getLogger(__name__)


def save_memory(content: str, metadata_json: str | Dict[str, Any] = "{}") -> Dict[str, Any]:
    if not content or not content.strip():
        return {"status": "error", "message": "Content cannot be empty."}

    try:
        embedding = embed_text(content)
    except EmbeddingError as e:
        return {"status": "error", "message": str(e)}

    if embedding is None:
        return {
            "status": "error",
            "message": (
                "CRITICAL: Embedding unavailable. Save aborted. "
                "Check EMBEDDER_MODE / fastembed install or gateway at EMBEDDER_URL."
            ),
        }

    metadata, err = parse_metadata(metadata_json)
    if err:
        return {"status": "error", "message": err}

    metadata = dict(metadata)
    metadata.setdefault("timestamp", datetime.now(timezone.utc).isoformat())
    warnings = collect_warnings(metadata)

    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    vec_str = vector_to_pg(embedding)

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM technical_docs WHERE content_hash = %s",
                (content_hash,),
            )
            existed = cur.fetchone() is not None

            cur.execute(
                """
                INSERT INTO technical_docs (content, metadata, embedding, content_hash)
                VALUES (%s, %s, %s::vector, %s)
                ON CONFLICT (content_hash)
                DO UPDATE SET
                    content = EXCLUDED.content,
                    metadata = EXCLUDED.metadata,
                    embedding = EXCLUDED.embedding,
                    updated_at = now()
                RETURNING id
                """,
                (content, json.dumps(metadata), vec_str, content_hash),
            )
            row_id = cur.fetchone()[0]
        conn.commit()
    except Exception as e:
        conn.rollback()
        logger.exception("save_memory failed")
        return {"status": "error", "message": str(e)}
    finally:
        conn.close()

    graph_sync: Dict[str, Any] = {"status": "skipped"}
    try:
        from memory_core.graph.sync import sync_memory_to_graph

        graph_sync = sync_memory_to_graph(row_id, metadata)
        if graph_sync.get("status") == "error":
            warnings.append(f"Neo4j sync failed: {graph_sync.get('message')}")
        elif graph_sync.get("status") == "skipped" and graph_sync.get("reason") == "neo4j unreachable":
            warnings.append("Neo4j unreachable — memory saved in Postgres only.")
    except Exception as e:
        logger.warning("graph sync skipped: %s", e)
        warnings.append(f"Neo4j sync exception: {e}")

    project = metadata.get("project")
    if project:
        for topic in metadata.get("topics") or []:
            if count_memories_for_topic(project, topic) >= CONSOLIDATE_MIN_MEMORIES:
                warnings.append(
                    f"Topic '{topic}' has enough memories — run: "
                    f"python scripts/consolidate_topics.py {project} {topic}"
                )

    return {
        "status": "success",
        "id": row_id,
        "action": "updated" if existed else "created",
        "warnings": warnings,
        "graph_sync": graph_sync,
        "message": f"Memory {'updated' if existed else 'stored'} with id {row_id}.",
    }
