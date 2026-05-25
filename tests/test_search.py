from unittest.mock import MagicMock, patch

from memory_core.search import search_memories


@patch("memory_core.search.fetch_topic_context", return_value=None)
@patch("memory_core.search.get_connection")
def test_search_returns_results(mock_conn, _topic_ctx, mock_embedding):
    conn = MagicMock()
    mock_conn.return_value = conn
    cur = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    cur.fetchall.return_value = [
        (1, "postgres port 5432", {"source": "cursor"}, 0.92),
    ]

    out = search_memories("database port", limit=5, project="Demo", rerank=False)
    assert out["status"] == "success"
    assert "5432" in out["results"][0]["content"]
