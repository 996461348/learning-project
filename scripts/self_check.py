"""Static + unit self-check (no Docker required for core checks)."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS, FAIL = "OK", "FAIL"
results: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


def main() -> int:
    print("=== shared-memory-mvp self-check ===\n")

    # Layout
    for rel in [
        "memory_core/store.py",
        "servers/memory_mcp.py",
        "docker/docker-compose.yml",
        ".cursor/mcp.json",
        "docs/MEMORY_CONTRACT.md",
    ]:
        record(f"file:{rel}", (ROOT / rel).is_file())

    # Imports
    try:
        from memory_core import save_memory, search_memories, check_health

        record("import memory_core", True)
    except Exception as e:
        record("import memory_core", False, str(e))

    # Metadata
    from memory_core.metadata_util import parse_metadata

    _, err = parse_metadata("{bad")
    record("metadata rejects invalid JSON", err is not None)

    # Empty content
    r = save_memory("", {"source": "cursor"})
    record("save rejects empty content", r.get("status") == "error")

    # Empty query
    from memory_core.search import search_memories as sm

    r2 = sm("")
    record("search rejects empty query", r2.get("status") == "error")

    # Embed abort (patched)
    import memory_core.store as store_mod

    orig = store_mod.embed_text
    store_mod.embed_text = lambda t: None
    r3 = save_memory("x", {"source": "cursor", "project": "T"})
    store_mod.embed_text = orig
    record("save aborts without embedding", r3.get("status") == "error")

    print()
    failed = 0
    for name, ok, detail in results:
        mark = PASS if ok else FAIL
        extra = f" — {detail}" if detail and not ok else ""
        print(f"  [{mark}] {name}{extra}")
        if not ok:
            failed += 1

    # Integration (when Postgres is up — 本机团队日常应全部 OK)
    try:
        from memory_core.health import check_health

        h = check_health()
        if h["postgres"]["ok"]:
            record("postgres reachable", True)
            record(
                "embedder probe",
                h["embedder"]["ok"],
                h["embedder"].get("error", ""),
            )
            record(
                "stack healthy",
                h.get("overall") == "healthy",
                h.get("overall", ""),
            )
        else:
            print("  [SKIP] Postgres not running — run .\\scripts\\setup.ps1 for full stack")
    except Exception as e:
        record("integration health", False, str(e))

    print(f"\n{len(results) - failed}/{len(results)} checks passed")
    if failed:
        print("\nFix: .\\scripts\\setup.ps1   or   python scripts/setup.py")
    else:
        print("\nOptional: python scripts/demo_validation.py")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
