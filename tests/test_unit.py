from unittest.mock import MagicMock, patch

import pytest

from memory_core.metadata_util import parse_metadata
from memory_core.store import save_memory
from memory_core.search import search_memories


def test_parse_metadata_invalid():
    data, err = parse_metadata("not json")
    assert data is None
    assert "Invalid" in err


def test_save_empty_content():
    r = save_memory("   ", {"source": "cursor"})
    assert r["status"] == "error"


def test_search_empty_query():
    r = search_memories("  ")
    assert r["status"] == "error"


def test_save_aborts_without_embedding(mock_embedding, monkeypatch):
    monkeypatch.setattr("memory_core.store.embed_text", lambda t: None)
    result = save_memory("test content", {"source": "cursor", "project": "P"})
    assert result["status"] == "error"


@patch("memory_core.store.get_connection")
def test_save_success(mock_conn, mock_embedding):
    conn = MagicMock()
    mock_conn.return_value = conn
    cur = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    cur.fetchone.side_effect = [None, (42,)]

    result = save_memory(
        "unique content xyz",
        {"source": "cursor", "project": "Test", "topics": ["api"], "entities": ["API"]},
    )
    assert result["status"] == "success"
    assert result["id"] == 42
    assert result["action"] == "created"


@patch("memory_core.store.get_connection")
def test_save_idempotent_update(mock_conn, mock_embedding):
    conn = MagicMock()
    mock_conn.return_value = conn
    cur = MagicMock()
    conn.cursor.return_value.__enter__.return_value = cur
    cur.fetchone.side_effect = [(10,), (10,)]

    result = save_memory("same", {"source": "claude_code", "project": "P"})
    assert result["action"] == "updated"
