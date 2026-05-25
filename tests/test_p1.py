from memory_core.hybrid import combine_candidate_scores, lexical_score, rrf_fuse
from memory_core.rerank import _rerank_lexical_fallback


def test_rrf_fuse_merges_lists():
    fused = rrf_fuse([[1, 2], [2, 3]])
    assert fused[2] > fused[1]
    assert fused[2] > fused[3]


def test_lexical_score_symbol_boost():
    meta = {"symbols": ["JwtService.verify"], "refs": ["src/auth/jwt.py"]}
    s = lexical_score("JwtService verify", "unrelated", meta, "JwtService.verify")
    assert s > 0.3


def test_kind_boost_decision():
    s = combine_candidate_scores(0.8, 0.2, "decision")
    s2 = combine_candidate_scores(0.8, 0.2, "bugfix")
    assert s > s2


def test_rerank_lexical_fallback_orders():
    docs = ["unrelated text", "JWT leeway=60s fixes clock skew 401"]
    metas = [{}, {"kind": "bugfix"}]
    ranked = _rerank_lexical_fallback("login 401 clock skew", docs, metas, 2, None)
    assert ranked[0][0] == 1


def test_search_returns_topic_context_field(mock_embedding):
    from unittest.mock import MagicMock, patch

    from memory_core.search import search_memories

    with patch("memory_core.search.fetch_topic_context", return_value={"topic": "auth", "content": "summary"}):
        with patch("memory_core.search.get_connection") as mock_conn:
            conn = MagicMock()
            mock_conn.return_value = conn
            cur = MagicMock()
            conn.cursor.return_value.__enter__.return_value = cur
            cur.fetchall.return_value = [
                (1, "postgres 5432", {"kind": "decision", "topics": ["docker"]}, 0.9),
            ]
            out = search_memories("database port", limit=3, project="Demo", rerank=False)
    assert out["status"] == "success"
    assert out["topic_context"]["topic"] == "auth"
    assert "search_modes" in out
