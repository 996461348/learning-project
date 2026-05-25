"""Topic-level summaries (light Tier-3 for coding)."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

import httpx

from memory_core.config import (
    CONSOLIDATE_MIN_MEMORIES,
    EMBED_DIM,
    LLM_API_BASE,
    LLM_API_KEY,
    LLM_MODEL,
)
from memory_core.db import get_connection
from memory_core.embedder import embed_text, vector_to_pg

logger = logging.getLogger(__name__)


def ensure_topic_summaries_table(conn=None) -> None:
    from pathlib import Path

    from memory_core.db import _split_sql_statements, get_connection

    own = conn is None
    if own:
        conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM information_schema.tables WHERE table_name = 'topic_summaries'"
            )
            if cur.fetchone():
                return
        schema_path = Path(__file__).parent / "schema_topic_summaries.sql"
        sql = schema_path.read_text(encoding="utf-8").replace("{{EMBED_DIM}}", str(EMBED_DIM))
        for stmt in _split_sql_statements(sql):
            if EMBED_DIM > 2000 and "topic_summaries_embedding_idx" in stmt:
                continue
            with conn.cursor() as cur:
                cur.execute(stmt)
        conn.commit()
    finally:
        if own and conn:
            conn.close()


def fetch_topic_context(
    query_vector: List[float],
    project: Optional[str],
    topics: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    if not project:
        return None
    ensure_topic_summaries_table()
    vec_str = vector_to_pg(query_vector)
    conditions = ["is_active = true", "project = %s"]
    params: List[Any] = [project]
    if topics:
        conditions.append("topic = ANY(%s::text[])")
        params.append(topics)

    sql = f"""
        SELECT id, project, topic, content, metadata,
               1 - (embedding <=> %s::vector) AS score
        FROM topic_summaries
        WHERE {" AND ".join(conditions)}
        ORDER BY embedding <=> %s::vector
        LIMIT 1
    """
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, [vec_str] + params + [vec_str])
            row = cur.fetchone()
        if not row:
            return None
        meta = row[4]
        if isinstance(meta, str):
            meta = json.loads(meta)
        return {
            "id": row[0],
            "project": row[1],
            "topic": row[2],
            "content": row[3],
            "metadata": meta,
            "score": round(float(row[5]), 4),
        }
    except Exception as e:
        logger.warning("fetch_topic_context failed: %s", e)
        return None
    finally:
        conn.close()


def count_memories_for_topic(project: str, topic: str) -> int:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT count(*) FROM technical_docs
                WHERE metadata->>'project' = %s
                  AND metadata->'topics' ? %s
                """,
                (project, topic),
            )
            return int(cur.fetchone()[0])
    finally:
        conn.close()


def list_topics_for_project(project: str) -> List[str]:
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT jsonb_array_elements_text(metadata->'topics') AS topic
                FROM technical_docs
                WHERE metadata->>'project' = %s
                """,
                (project,),
            )
            return [r[0] for r in cur.fetchall() if r[0]]
    finally:
        conn.close()


def consolidate_topic(project: str, topic: str) -> Dict[str, Any]:
    """Merge memories for project+topic into one active topic summary."""
    ensure_topic_summaries_table()
    count = count_memories_for_topic(project, topic)
    if count < CONSOLIDATE_MIN_MEMORIES:
        return {
            "status": "skipped",
            "message": f"Only {count} memories for topic '{topic}' (need {CONSOLIDATE_MIN_MEMORIES}).",
        }

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT content, metadata FROM technical_docs
                WHERE metadata->>'project' = %s AND metadata->'topics' ? %s
                ORDER BY updated_at DESC
                LIMIT 30
                """,
                (project, topic),
            )
            rows = cur.fetchall()
            cur.execute(
                """
                SELECT content FROM topic_summaries
                WHERE project = %s AND topic = %s AND is_active = true
                LIMIT 1
                """,
                (project, topic),
            )
            prior = cur.fetchone()
    finally:
        conn.close()

    if not rows:
        return {"status": "error", "message": "No memories found for consolidation."}

    prior_text = prior[0] if prior else ""
    facts = []
    for i, (content, meta) in enumerate(rows, 1):
        m = meta if isinstance(meta, dict) else json.loads(meta)
        kind = m.get("kind", "fact")
        facts.append(f"{i}. [{kind}] {content}")

    narrative = _synthesize_summary(project, topic, prior_text, facts)
    if not narrative:
        return {"status": "error", "message": "LLM synthesis failed."}

    embedding = embed_text(narrative)
    if embedding is None:
        return {"status": "error", "message": "Embedding failed for summary."}

    vec_str = vector_to_pg(embedding)
    metadata = {"project": project, "topic": topic, "source_count": len(rows)}

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE topic_summaries SET is_active = false, updated_at = now()
                WHERE project = %s AND topic = %s AND is_active = true
                RETURNING id
                """,
                (project, topic),
            )
            superseded = cur.fetchone()
            superseded_id = superseded[0] if superseded else None

            cur.execute(
                """
                INSERT INTO topic_summaries
                    (project, topic, content, metadata, embedding, is_active, supersedes_id)
                VALUES (%s, %s, %s, %s, %s::vector, true, %s)
                RETURNING id
                """,
                (project, topic, narrative, json.dumps(metadata), vec_str, superseded_id),
            )
            new_id = cur.fetchone()[0]
        conn.commit()
    except Exception as e:
        conn.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        conn.close()

    return {
        "status": "success",
        "id": new_id,
        "project": project,
        "topic": topic,
        "message": f"Consolidated {len(rows)} memories into topic summary {new_id}.",
    }


def _synthesize_summary(project: str, topic: str, prior: str, facts: List[str]) -> Optional[str]:
    if not LLM_API_KEY:
        return _fallback_summary(topic, prior, facts)

    system = (
        "You synthesize coding project memories into one concise technical narrative. "
        "Only include claims supported by the listed facts. Use Chinese if facts are Chinese."
    )
    user = (
        f"Project: {project}\nTopic: {topic}\n\n"
        f"Previous summary (update cumulatively, do not discard valid prior facts):\n{prior or '(none)'}\n\n"
        f"New/related facts:\n" + "\n".join(facts) + "\n\n"
        "Write a short markdown summary with sections: 背景, 当前结论, 影响范围, 勿做."
    )
    try:
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(
                LLM_API_BASE.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {LLM_API_KEY}"},
                json={
                    "model": LLM_MODEL,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "temperature": 0.2,
                },
            )
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        logger.warning("LLM consolidation failed: %s", e)
        return _fallback_summary(topic, prior, facts)


def _fallback_summary(topic: str, prior: str, facts: List[str]) -> str:
    body = "\n".join(facts[:10])
    return f"## {topic} 主题摘要\n\n### 先前摘要\n{prior or '(无)'}\n\n### 合并事实\n{body}"
