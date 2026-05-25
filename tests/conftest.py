import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _patch_embed(monkeypatch, fn):
    monkeypatch.setattr("memory_core.embedder.embed_text", fn)
    monkeypatch.setattr("memory_core.store.embed_text", fn)
    monkeypatch.setattr("memory_core.search.embed_text", fn)


@pytest.fixture
def mock_embedding(monkeypatch):
    from memory_core.config import EMBED_DIM

    def fake_embed(text: str):
        import hashlib

        h = hashlib.sha256(text.encode()).digest()
        return [(h[i % len(h)] / 255.0) * 2 - 1 for i in range(EMBED_DIM)]

    _patch_embed(monkeypatch, fake_embed)
    monkeypatch.setattr("memory_core.summaries.embed_text", fake_embed)


@pytest.fixture
def uniform_embedding(monkeypatch):
    from memory_core.config import EMBED_DIM

    vec = [0.01] * EMBED_DIM
    _patch_embed(monkeypatch, lambda text: vec)


def _pg_available() -> bool:
    if os.environ.get("SKIP_INTEGRATION") == "1":
        return False
    try:
        from memory_core.db import get_connection

        conn = get_connection()
        conn.close()
        return True
    except Exception:
        return False


requires_pg = pytest.mark.skipif(
    not _pg_available(),
    reason="Postgres not available — run: docker compose -f docker/docker-compose.yml up -d",
)
