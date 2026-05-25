"""Neo4j graph layer tests."""

import pytest

from memory_core.graph.normalize import canonical_name, parse_file_ref
from memory_core.graph.client import neo4j_available

try:
    from tests.conftest import _pg_available
except ImportError:
    from conftest import _pg_available


def test_canonical_name():
    assert canonical_name("JwtService.verify") == "jwtservice.verify"
    assert canonical_name("  JWT  ") == "jwt"


def test_parse_file_ref():
    assert parse_file_ref("src/a.py#L10") == "src/a.py"
    assert parse_file_ref("bad") == "bad"


@pytest.mark.skipif(not neo4j_available(), reason="Neo4j not running")
@pytest.mark.skipif(not _pg_available(), reason="Postgres not running")
def test_graph_save_and_expand(mock_embedding):
    from memory_core import save_memory, search_memories
    from memory_core.graph.query import expand_from_memory_ids, expand_from_symbol

    project = "GraphTest"
    meta = {
        "source": "cursor",
        "project": project,
        "topics": ["auth"],
        "entities": ["JWT"],
        "symbols": ["JwtService.verify"],
        "refs": ["src/auth/jwt.py#L1"],
        "kind": "bugfix",
    }
    r1 = save_memory("JWT clock skew needs leeway 60s", meta)
    assert r1["status"] == "success"
    assert r1.get("graph_sync", {}).get("status") in ("success", "skipped")

    r2 = save_memory(
        "Do not bypass CacheService for Redis",
        {
            **meta,
            "entities": ["JWT", "CacheService"],
            "kind": "decision",
        },
    )
    assert r2["status"] == "success"

    if neo4j_available() and r1.get("graph_sync", {}).get("status") == "success":
        exp = expand_from_memory_ids(project, [r1["id"]], depth=1, limit=5)
        assert exp["status"] == "success"

        by_sym = expand_from_symbol(project, "JwtService.verify", limit=5)
        assert by_sym["status"] == "success"
        assert by_sym["count"] >= 1

        search = search_memories("JWT leeway", limit=5, project=project)
        assert search["status"] == "success"
        if "graph" in search.get("search_modes", []):
            assert any(r.get("via_graph") for r in search["results"]) or len(
                search["results"]
            ) >= 1
