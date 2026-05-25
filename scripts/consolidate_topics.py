"""Consolidate project memories into topic summaries. Usage: python scripts/consolidate_topics.py MyProject [topic]"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from memory_core.db import ensure_schema
from memory_core.summaries import consolidate_topic, list_topics_for_project


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/consolidate_topics.py <project> [topic]")
        return 1

    project = sys.argv[1]
    topic_arg = sys.argv[2] if len(sys.argv) > 2 else None

    ensure_schema()

    topics = [topic_arg] if topic_arg else list_topics_for_project(project)
    if not topics:
        print(f"No topics found for project '{project}'.")
        return 1

    failed = 0
    for topic in topics:
        result = consolidate_topic(project, topic)
        print(f"[{topic}] {result.get('status')}: {result.get('message', result)}")
        if result.get("status") not in ("success", "skipped"):
            failed += 1

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
