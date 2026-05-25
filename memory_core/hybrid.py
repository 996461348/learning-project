"""Hybrid scoring: vector rank + lexical/symbol signals + kind boost."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

KIND_BOOST = {
    "decision": 0.06,
    "constraint": 0.06,
    "api_contract": 0.03,
    "bugfix": 0.0,
}


def _query_tokens(query: str) -> List[str]:
    return [t for t in re.findall(r"[a-zA-Z0-9_./#-]+", query.lower()) if len(t) >= 2]


def lexical_score(query: str, content: str, metadata: Dict[str, Any], symbol: Optional[str]) -> float:
    tokens = _query_tokens(query)
    if not tokens:
        return 0.0
    hay = content.lower()
    meta_text = json.dumps(metadata, ensure_ascii=False).lower()
    hits = sum(1 for t in tokens if t in hay or t in meta_text)
    score = hits / len(tokens)
    if symbol:
        sym = symbol.lower()
        symbols = metadata.get("symbols") or []
        refs = metadata.get("refs") or []
        if sym in hay or sym in meta_text:
            score += 0.25
        if any(sym in str(s).lower() for s in symbols):
            score += 0.2
        if any(sym in str(r).lower() for r in refs):
            score += 0.15
    return min(score, 1.0)


def kind_boost(kind: Optional[str]) -> float:
    if not kind:
        return 0.0
    return KIND_BOOST.get(kind, 0.0)


def rrf_fuse(rank_lists: List[List[int]], k: int = 60) -> Dict[int, float]:
    """Fuse ranked id lists with reciprocal rank fusion."""
    scores: Dict[int, float] = {}
    for ranks in rank_lists:
        for rank, doc_id in enumerate(ranks):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
    return scores


def combine_candidate_scores(
    vector_score: float,
    lexical: float,
    kind: Optional[str],
    hybrid_weight: float = 0.35,
) -> float:
    base = (1.0 - hybrid_weight) * vector_score + hybrid_weight * lexical
    return min(base + kind_boost(kind), 1.0)
