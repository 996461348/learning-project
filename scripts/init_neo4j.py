"""Apply Neo4j constraints and optionally rebuild graph from Postgres."""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory_core.config import NEO4J_PASSWORD, NEO4J_URI, NEO4J_USER
from memory_core.graph.client import get_driver, neo4j_available, reset_availability_cache


def apply_constraints() -> None:
    cypher_path = Path(__file__).resolve().parent.parent / "memory_core" / "graph" / "constraints.cypher"
    statements = [
        s.strip()
        for s in cypher_path.read_text(encoding="utf-8").split(";")
        if s.strip() and not s.strip().startswith("//")
    ]
    driver = get_driver()
    with driver.session() as session:
        for stmt in statements:
            session.run(stmt)
    print(f"Neo4j constraints applied ({len(statements)} statements)")


def wait_neo4j(timeout: int = 90) -> bool:
    reset_availability_cache()
    deadline = time.time() + timeout
    while time.time() < deadline:
        if neo4j_available():
            return True
        print("Waiting for Neo4j...")
        time.sleep(3)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wait", type=int, default=60, help="Seconds to wait for Neo4j")
    parser.add_argument("--rebuild", action="store_true", help="Sync all Postgres rows to graph")
    args = parser.parse_args()

    print(f"Neo4j URI: {NEO4J_URI} user={NEO4J_USER}")
    if not wait_neo4j(args.wait):
        print("FAIL: Neo4j not reachable. Run: docker compose -f docker/docker-compose.yml up -d")
        return 1

    apply_constraints()

    if args.rebuild:
        import runpy

        runpy.run_path(str(Path(__file__).parent / "rebuild_graph.py"), run_name="__main__")

    return 0


if __name__ == "__main__":
    sys.exit(main())
