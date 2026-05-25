import uuid

import pytest

from memory_core import save_memory, search_memories
from memory_core.db import ensure_schema

from conftest import requires_pg


@pytest.fixture(autouse=True)
def setup_schema():
    from conftest import _pg_available

    if not _pg_available():
        pytest.skip("Postgres not available")
    ensure_schema()


@requires_pg
def test_roundtrip(uniform_embedding):
    token = uuid.uuid4().hex[:8]
    content = f"集成测试-{token}：API 网关超时 30 秒。"
    save_memory(
        content,
        {"source": "cursor", "project": "IntegrationTest", "topics": ["api"], "entities": ["GW"]},
    )
    found = search_memories("API 网关超时", limit=5, project="IntegrationTest")
    assert any(token in r["content"] for r in found.get("results", []))
