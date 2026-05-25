"""Graph expansion queries (Neo4j)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from memory_core.config import GRAPH_EXPAND_DEPTH, GRAPH_EXPAND_LIMIT
from memory_core.db import get_connection
from memory_core.graph.client import is_graph_enabled, neo4j_available
from memory_core.graph.normalize import canonical_name
import json

logger = logging.getLogger(__name__)


def _parse_metadata(meta: Any) -> Dict[str, Any]:
    if isinstance(meta, dict):
        return meta
    if isinstance(meta, str):
        return json.loads(meta)
    return {}

_EXPAND_FROM_SEEDS = """
MATCH (p:Project {name: $project})-[:HAS_MEMORY]->(seed:Memory)
WHERE seed.id IN $seed_ids
MATCH (seed)-[:MENTIONS]->(hub)
MATCH (hub)<-[:MENTIONS]-(neighbor:Memory)<-[:HAS_MEMORY]-(p)
WHERE neighbor.id <> seed.id
RETURN DISTINCT neighbor.id AS id,
       labels(hub)[0] AS hub_type,
       coalesce(hub.name, hub.path) AS hub_name
LIMIT $limit
"""

_EXPAND_FROM_SYMBOL = """
MATCH (p:Project {name: $project})-[:HAS_MEMORY]->(m:Memory)-[:MENTIONS]->(s:Symbol {name: $symbol})
RETURN DISTINCT m.id AS id
LIMIT $limit
"""


def expand_from_memory_ids(
    project: str,
    seed_ids: List[int],
    *,
    depth: Optional[int] = None,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    if not project or not seed_ids:
        return {"status": "skipped", "memory_ids": [], "results": []}
    if not is_graph_enabled() or not neo4j_available():
        return {"status": "skipped", "reason": "neo4j unavailable", "memory_ids": [], "results": []}

    depth = depth if depth is not None else GRAPH_EXPAND_DEPTH
    limit = limit if limit is not None else GRAPH_EXPAND_LIMIT

    try:
        from memory_core.graph.client import get_driver

        driver = get_driver()
        seeds = {int(i) for i in seed_ids}
        frontier = list(seeds)
        discovered: set[int] = set(seeds)
        reasons: Dict[int, str] = {}
        with driver.session() as session:
            for _ in range(max(1, min(depth, 3))):
                if not frontier:
                    break
                batch = frontier[:limit]
                rows = session.run(
                    _EXPAND_FROM_SEEDS,
                    project=project,
                    seed_ids=batch,
                    limit=limit,
                )
                frontier = []
                for r in rows:
                    nid = int(r["id"])
                    if nid not in discovered:
                        discovered.add(nid)
                        frontier.append(nid)
                        ht, hn = r.get("hub_type"), r.get("hub_name")
                        if ht and hn:
                            reasons[nid] = f"shared {ht}:{hn}"
        neighbor_ids = [i for i in discovered if i not in seeds][:limit]
        results = _load_memories_by_ids(neighbor_ids, project)
        for item in results:
            if item["id"] in reasons:
                item["graph_reason"] = reasons[item["id"]]
        return {
            "status": "success",
            "depth": depth,
            "seed_ids": seed_ids,
            "memory_ids": neighbor_ids,
            "count": len(results),
            "results": results,
        }
    except Exception as e:
        logger.exception("expand_from_memory_ids failed")
        return {"status": "error", "message": str(e), "memory_ids": [], "results": []}


def expand_from_symbol(
    project: str,
    symbol: str,
    *,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    if not project or not symbol:
        return {"status": "error", "message": "project and symbol required", "results": []}
    if not is_graph_enabled() or not neo4j_available():
        return {"status": "skipped", "reason": "neo4j unavailable", "results": []}

    limit = limit if limit is not None else GRAPH_EXPAND_LIMIT
    sym = canonical_name(symbol) or symbol

    try:
        from memory_core.graph.client import get_driver

        driver = get_driver()
        with driver.session() as session:
            rows = session.run(
                _EXPAND_FROM_SYMBOL,
                project=project,
                symbol=sym,
                limit=limit,
            )
            ids = [int(r["id"]) for r in rows if r["id"] is not None]
        results = _load_memories_by_ids(ids, project)
        return {
            "status": "success",
            "project": project,
            "symbol": sym,
            "count": len(results),
            "results": results,
        }
    except Exception as e:
        logger.exception("expand_from_symbol failed")
        return {"status": "error", "message": str(e), "results": []}


def _load_memories_by_ids(memory_ids: List[int], project: str) -> List[Dict[str, Any]]:
    if not memory_ids:
        return []
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, content, metadata
                FROM technical_docs
                WHERE id = ANY(%s) AND metadata->>'project' = %s
                ORDER BY updated_at DESC
                """,
                (memory_ids, project),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    by_id: Dict[int, Dict[str, Any]] = {}
    for doc_id, content, meta in rows:
        by_id[int(doc_id)] = {
            "id": int(doc_id),
            "content": content,
            "metadata": _parse_metadata(meta),
            "via_graph": True,
            "score": 0.35,
        }
    return [by_id[i] for i in memory_ids if i in by_id]


def merge_graph_into_search_results(
    vector_results: List[Dict[str, Any]],
    project: Optional[str],
    *,
    limit: int,
) -> tuple[List[Dict[str, Any]], bool]:
    """Append 1-hop graph neighbors not already in vector hits."""
    from memory_core.config import GRAPH_SEARCH_ENABLED

    if not project or not GRAPH_SEARCH_ENABLED or not vector_results:
        return vector_results, False

    seed_ids = [int(r["id"]) for r in vector_results[: min(5, len(vector_results))]]
    expanded = expand_from_memory_ids(project, seed_ids, depth=1, limit=limit)
    if expanded.get("status") != "success":
        return vector_results, False

    seen = {int(r["id"]) for r in vector_results}
    merged = list(vector_results)
    for item in expanded.get("results") or []:
        mid = int(item["id"])
        if mid not in seen:
            seen.add(mid)
            merged.append(item)
    # 扩展已执行即标记 graph（即使邻居已在向量 Top-K 中）
    return merged[:limit], True
