"""Neo4j graph functional validation (requires Postgres + Neo4j + embedder)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory_core import check_health, save_memory, search_memories
from memory_core.graph.query import expand_from_memory_ids, expand_from_symbol

PROJECT = "GraphValidationDemo"
MARK_OK, MARK_FAIL = "[OK]", "[FAIL]"


def main() -> int:
    results: list[tuple[str, bool, str]] = []

    health = check_health()
    if not health.get("neo4j", {}).get("ok"):
        print("Neo4j not healthy:", health.get("neo4j"))
        print("Run: python scripts/init_neo4j.py")
        return 1
    if health.get("overall") != "healthy":
        print("Stack not healthy:", health)
        return 1

    meta_a = {
        "source": "cursor",
        "project": PROJECT,
        "topics": ["auth"],
        "entities": ["JWT"],
        "symbols": ["JwtService.verify"],
        "refs": ["src/auth/jwt.py#L10"],
        "kind": "bugfix",
    }
    meta_b = {
        "source": "claude_code",
        "project": PROJECT,
        "topics": ["auth"],
        "entities": ["JWT", "CacheService"],
        "symbols": ["CacheService.get"],
        "kind": "decision",
    }

    r1 = save_memory("GRAPH-DEMO-A: JWT leeway 60s fixes clock skew 401.", meta_a)
    ok_save = r1.get("status") == "success" and r1.get("graph_sync", {}).get("status") == "success"
    results.append(("save_with_graph_sync", ok_save, str(r1.get("graph_sync"))))

    r2 = save_memory("GRAPH-DEMO-B: Never call Redis directly, use CacheService.", meta_b)
    results.append(("save_related_entity", r2.get("status") == "success", ""))

    exp = expand_from_memory_ids(PROJECT, [r1["id"]], depth=1, limit=5)
    hit_b = (
        exp.get("status") == "success"
        and any("GRAPH-DEMO-B" in x.get("content", "") for x in exp.get("results", []))
    )
    results.append(("expand_via_shared_JWT_entity", hit_b, f"ids={exp.get('memory_ids')}"))

    sym = expand_from_symbol(PROJECT, "JwtService.verify", limit=3)
    hit_a = (
        sym.get("status") == "success"
        and any("GRAPH-DEMO-A" in x.get("content", "") for x in sym.get("results", []))
    )
    results.append(("expand_from_symbol", hit_a, ""))

    search = search_memories("JWT clock skew", limit=5, project=PROJECT)
    has_graph_mode = "graph" in search.get("search_modes", [])
    results.append(("search_includes_graph_mode", has_graph_mode, str(search.get("search_modes"))))

    failed = 0
    print("\n--- Graph demo results ---")
    for name, ok, detail in results:
        print(f"  {MARK_OK if ok else MARK_FAIL} {name}" + (f" — {detail}" if detail and not ok else ""))
        if not ok:
            failed += 1
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
