import json
import re
from typing import Any, Dict, List, Optional, Tuple

from memory_core.config import HYBRID_ENABLED, RERANK_ENABLED
from memory_core.db import get_connection
from memory_core.embedder import embed_text, vector_to_pg
from memory_core.exceptions import EmbeddingError
from memory_core.hybrid import combine_candidate_scores, lexical_score, rrf_fuse
from memory_core.rerank import rerank_documents
from memory_core.summaries import fetch_topic_context


def _parse_metadata(meta: Any) -> Dict[str, Any]:
    if isinstance(meta, dict):
        return meta
    if isinstance(meta, str):
        return json.loads(meta)
    return {}


def _build_filters(
    project: Optional[str],
    topics: Optional[List[str]],
    kind: Optional[str],
    symbol: Optional[str],
) -> Tuple[str, List[Any]]:
    conditions = ["TRUE"]
    params: List[Any] = []

    if project:
        conditions.append("metadata->>'project' = %s")
        params.append(project)

    if topics:
        conditions.append("metadata->'topics' ?| %s::text[]")
        params.append(topics)

    if kind:
        conditions.append("metadata->>'kind' = %s")
        params.append(kind)

    if symbol:
        conditions.append(
            "(metadata->'symbols' ? %s OR metadata->'entities' ? %s "
            "OR metadata->'refs' ? %s OR content ILIKE %s OR metadata::text ILIKE %s)"
        )
        sym_like = f"%{symbol}%"
        params.extend([symbol, symbol, symbol, sym_like, sym_like])

    return " AND ".join(conditions), params


def _vector_candidates(
    vec_str: str,
    where_sql: str,
    params: List[Any],
    candidate_limit: int,
) -> List[Tuple[int, str, Dict[str, Any], float]]:
    sql = f"""
        SELECT id, content, metadata,
               1 - (embedding <=> %s::vector) AS score
        FROM technical_docs
        WHERE {where_sql}
        ORDER BY embedding <=> %s::vector
        LIMIT %s
    """
    full_params = [vec_str] + params + [vec_str, candidate_limit]

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, full_params)
            rows = cur.fetchall()
    finally:
        conn.close()

    out = []
    for row in rows:
        out.append((row[0], row[1], _parse_metadata(row[2]), float(row[3])))
    return out


def _lexical_candidates(
    query: str,
    where_sql: str,
    params: List[Any],
    limit: int,
) -> List[Tuple[int, str, Dict[str, Any], float]]:
    tokens = [t for t in re.findall(r"[a-zA-Z0-9_./#-]+", query) if len(t) >= 2]
    if not tokens:
        return []

    lex_conditions = []
    lex_params: List[Any] = list(params)
    for token in tokens[:5]:
        like = f"%{token}%"
        lex_conditions.append("(content ILIKE %s OR metadata::text ILIKE %s)")
        lex_params.extend([like, like])

    lex_where = f"{where_sql} AND ({' OR '.join(lex_conditions)})"
    sql = f"""
        SELECT id, content, metadata, 0.5 AS score
        FROM technical_docs
        WHERE {lex_where}
        ORDER BY updated_at DESC
        LIMIT %s
    """
    lex_params.append(limit)

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, lex_params)
            rows = cur.fetchall()
    finally:
        conn.close()

    return [(r[0], r[1], _parse_metadata(r[2]), float(r[3])) for r in rows]


def search_memories(
    query: str,
    limit: int = 5,
    project: Optional[str] = None,
    topics: Optional[List[str]] = None,
    kind: Optional[str] = None,
    symbol: Optional[str] = None,
    hybrid: Optional[bool] = None,
    rerank: Optional[bool] = None,
) -> Dict[str, Any]:
    if not query or not query.strip():
        return {"status": "error", "message": "Query cannot be empty.", "results": []}

    limit = max(1, min(limit, 50))
    use_hybrid = HYBRID_ENABLED if hybrid is None else hybrid
    use_rerank = RERANK_ENABLED if rerank is None else rerank

    try:
        embedding = embed_text(query)
    except EmbeddingError as e:
        return {"status": "error", "message": str(e), "results": []}

    if embedding is None:
        return {
            "status": "error",
            "message": "Embedding unavailable — cannot run semantic search.",
            "results": [],
        }

    topic_context = fetch_topic_context(embedding, project, topics)

    vec_str = vector_to_pg(embedding)
    where_sql, params = _build_filters(project, topics, kind, symbol)
    candidate_limit = max(limit * 4, 20)

    vector_rows = _vector_candidates(vec_str, where_sql, params, candidate_limit)
    lexical_rows = _lexical_candidates(query, where_sql, params, candidate_limit) if use_hybrid else []

    by_id: Dict[int, Tuple[str, Dict[str, Any], float]] = {}
    vector_rank = []
    lexical_rank = []

    for doc_id, content, meta, vscore in vector_rows:
        by_id[doc_id] = (content, meta, vscore)
        vector_rank.append(doc_id)

    for doc_id, content, meta, _ in lexical_rows:
        if doc_id not in by_id:
            by_id[doc_id] = (content, meta, 0.0)
        lexical_rank.append(doc_id)

    if use_hybrid and lexical_rank:
        fused = rrf_fuse([vector_rank, lexical_rank])
    else:
        fused = {doc_id: 1.0 / (i + 1) for i, doc_id in enumerate(vector_rank)}

    pre_rerank: List[Dict[str, Any]] = []
    for doc_id, fuse_score in sorted(fused.items(), key=lambda x: x[1], reverse=True)[:candidate_limit]:
        content, meta, vscore = by_id[doc_id]
        doc_kind = meta.get("kind")
        lex = lexical_score(query, content, meta, symbol)
        combined = combine_candidate_scores(vscore, lex, doc_kind)
        pre_rerank.append(
            {
                "id": doc_id,
                "content": content,
                "metadata": meta,
                "vector_score": round(vscore, 4),
                "lexical_score": round(lex, 4),
                "score": round(combined, 4),
            }
        )

    pre_rerank.sort(key=lambda x: x["score"], reverse=True)
    docs = [r["content"] for r in pre_rerank]
    metas = [r["metadata"] for r in pre_rerank]

    final_results = pre_rerank
    rerank_applied = False

    if use_rerank and docs:
        ranked = rerank_documents(query, docs, metas, limit, symbol=symbol)
        if ranked is not None:
            rerank_applied = True
            final_results = []
            for idx, rscore in ranked[:limit]:
                item = dict(pre_rerank[idx])
                item["rerank_score"] = round(rscore, 4)
                item["score"] = round(rscore, 4)
                final_results.append(item)

    if not rerank_applied:
        final_results = pre_rerank[:limit]

    graph_merged = False
    if project:
        from memory_core.graph.query import merge_graph_into_search_results

        final_results, graph_merged = merge_graph_into_search_results(
            final_results, project, limit=limit
        )

    modes = ["vector"]
    if use_hybrid:
        modes.append("hybrid")
    if rerank_applied:
        modes.append("rerank")
    if graph_merged:
        modes.append("graph")

    return {
        "status": "success",
        "query": query,
        "search_modes": modes,
        "topic_context": topic_context,
        "filters": {
            "project": project,
            "topics": topics,
            "kind": kind,
            "symbol": symbol,
        },
        "count": len(final_results),
        "results": final_results,
    }
