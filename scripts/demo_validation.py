"""Cross-tool validation demo (requires Postgres + embedder)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory_core import check_health, save_memory, search_memories
from memory_core.db import get_connection

PROJECT = "ValidationDemo"
MARK_OK, MARK_FAIL = "[OK]", "[FAIL]"


def main() -> int:
    results: list[tuple[str, bool]] = []

    health = check_health()
    if health.get("overall") != "healthy":
        print("Health check failed:")
        print(health)
        print("\nStart Postgres: docker compose -f docker/docker-compose.yml up -d")
        print("Then: python scripts/init_db.py")
        return 1

    secret_cursor = "验证-DEMO-CURSOR：生产库端口 5432，禁止改 Docker 映射。"
    secret_claude = "验证-DEMO-CLAUDE：JWT leeway=60s 解决 clock skew 401。"

    r1 = save_memory(
        secret_cursor,
        {
            "source": "cursor",
            "project": PROJECT,
            "topics": ["postgres", "docker"],
            "entities": ["Postgres"],
            "kind": "decision",
        },
    )
    results.append(("cursor_save", r1.get("status") == "success"))

    s1 = search_memories("生产库端口", limit=3, project=PROJECT)
    hit_cursor = (
        s1.get("status") == "success"
        and s1.get("results")
        and "5432" in s1["results"][0]["content"]
    )
    results.append(("claude_reads_cursor", hit_cursor))

    r2 = save_memory(
        secret_claude,
        {
            "source": "claude_code",
            "project": PROJECT,
            "topics": ["auth"],
            "entities": ["JWT"],
            "kind": "bugfix",
        },
    )
    results.append(("claude_save", r2.get("status") == "success"))

    s2 = search_memories("登录 401 clock skew", limit=3, project=PROJECT)
    results.append(
        (
            "cursor_reads_claude",
            s2.get("status") == "success"
            and any("leeway" in r["content"] for r in s2.get("results", [])),
        )
    )

    r3 = save_memory(secret_cursor, {"source": "claude_code", "project": PROJECT})
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT count(*) FROM technical_docs WHERE content LIKE %s",
            ("%验证-DEMO-CURSOR%",),
        )
        count = cur.fetchone()[0]
    conn.close()
    results.append(
        ("idempotent", r3.get("action") == "updated" and count == 1)
    )

    save_memory(
        "Docker Compose 启动 Postgres",
        {"source": "cursor", "project": PROJECT, "topics": ["docker"], "entities": ["Docker"]},
    )
    save_memory(
        "K8s Ingress 暴露 Postgres",
        {"source": "cursor", "project": PROJECT, "topics": ["k8s"], "entities": ["K8s"]},
    )
    sd = search_memories("暴露数据库", limit=3, project=PROJECT, topics=["docker"])
    sk = search_memories("暴露数据库", limit=3, project=PROJECT, topics=["k8s"])
    results.append(
        (
            "topics_docker",
            bool(sd.get("results"))
            and all("docker" in (r.get("metadata") or {}).get("topics", []) for r in sd["results"]),
        )
    )
    results.append(
        (
            "topics_k8s",
            bool(sk.get("results"))
            and all("k8s" in (r.get("metadata") or {}).get("topics", []) for r in sk["results"]),
        )
    )

    failed = 0
    print("\n--- Demo results ---")
    for name, ok in results:
        print(f"  {MARK_OK if ok else MARK_FAIL} {name}")
        if not ok:
            failed += 1
    print(f"\n{len(results) - failed}/{len(results)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
