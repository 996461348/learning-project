"""CLI for Claude Code."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memory_core import check_health, save_memory, search_memories
from memory_core.summaries import consolidate_topic


def main() -> None:
    parser = argparse.ArgumentParser(description="Shared memory CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search")
    p_search.add_argument("query")
    p_search.add_argument("limit", nargs="?", type=int, default=5)
    p_search.add_argument("--project", default=None)
    p_search.add_argument("--topics", default=None, help="Comma-separated")
    p_search.add_argument("--kind", default=None, help="bugfix | decision | constraint | api_contract")
    p_search.add_argument("--symbol", default=None, help="Function/class/module/file symbol")
    p_search.add_argument("--no-hybrid", action="store_true")
    p_search.add_argument("--no-rerank", action="store_true")

    p_save = sub.add_parser("save")
    p_save.add_argument("content")
    p_save.add_argument("metadata", nargs="?", default="{}")

    p_consolidate = sub.add_parser("consolidate", help="Build topic summary from memories")
    p_consolidate.add_argument("project")
    p_consolidate.add_argument("topic")

    sub.add_parser("health")

    args = parser.parse_args()

    if args.command == "search":
        topics = (
            [t.strip() for t in args.topics.split(",") if t.strip()]
            if args.topics
            else None
        )
        out = search_memories(
            args.query,
            limit=args.limit,
            project=args.project,
            topics=topics,
            kind=args.kind,
            symbol=args.symbol,
            hybrid=False if args.no_hybrid else None,
            rerank=False if args.no_rerank else None,
        )
    elif args.command == "save":
        out = save_memory(args.content, args.metadata)
    elif args.command == "consolidate":
        out = consolidate_topic(args.project, args.topic)
    else:
        out = check_health()

    print(json.dumps(out, ensure_ascii=False, indent=2))
    if isinstance(out, dict) and out.get("status") == "error":
        sys.exit(1)


if __name__ == "__main__":
    main()
