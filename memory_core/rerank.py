"""Optional cross-encoder reranking via OpenAI-compatible API."""

from __future__ import annotations

import logging
from typing import List, Optional, Tuple

import httpx

from memory_core.config import RERANK_API_BASE, RERANK_API_KEY, RERANK_ENABLED, RERANK_MODEL
from memory_core.hybrid import lexical_score

logger = logging.getLogger(__name__)


def rerank_documents(
    query: str,
    documents: List[str],
    metadatas: List[dict],
    top_k: int,
    symbol: Optional[str] = None,
) -> Optional[List[Tuple[int, float]]]:
    """
    Return list of (original_index, score) sorted by relevance, or None if rerank skipped.
    """
    if not RERANK_ENABLED or not documents:
        return None

    api_result = _rerank_via_api(query, documents, top_k)
    if api_result is not None:
        return api_result

    return _rerank_lexical_fallback(query, documents, metadatas, top_k, symbol)


def _rerank_via_api(query: str, documents: List[str], top_k: int) -> Optional[List[Tuple[int, float]]]:
    if not RERANK_API_KEY:
        return None
    url = RERANK_API_BASE.rstrip("/") + "/rerank"
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                url,
                headers={"Authorization": f"Bearer {RERANK_API_KEY}"},
                json={
                    "model": RERANK_MODEL,
                    "query": query,
                    "documents": documents,
                    "top_n": min(top_k, len(documents)),
                },
            )
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        logger.warning("Rerank API failed: %s", e)
        return None

    if not isinstance(data, dict):
        logger.warning("Rerank API returned non-object JSON: %r", data)
        return None

    results = data.get("results") or data.get("data") or []
    if not isinstance(results, list):
        return None
    out: List[Tuple[int, float]] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        idx = item.get("index")
        if idx is None:
            doc_field = item.get("document")
            if isinstance(doc_field, dict):
                idx = doc_field.get("index")
        if idx is None:
            continue
        try:
            score = float(item.get("relevance_score", item.get("score", 0.0)))
            out.append((int(idx), score))
        except (TypeError, ValueError):
            continue
    return out if out else None


def _rerank_lexical_fallback(
    query: str,
    documents: List[str],
    metadatas: List[dict],
    top_k: int,
    symbol: Optional[str],
) -> List[Tuple[int, float]]:
    scored = []
    for i, (doc, meta) in enumerate(zip(documents, metadatas)):
        scored.append((i, lexical_score(query, doc, meta, symbol)))
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_k]
