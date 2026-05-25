"""MCP server for Cursor."""

import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastmcp import FastMCP

from memory_core import check_health, save_memory, search_memories
from memory_core.graph.query import expand_from_memory_ids, expand_from_symbol
from memory_core.summaries import consolidate_topic

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
mcp = FastMCP("shared-memory")


@mcp.tool()
def memory_search(
    query: str,
    limit: int = 5,
    project: str | None = None,
    topics: str | None = None,
    kind: str | None = None,
    symbol: str | None = None,
    use_hybrid: bool = True,
    use_rerank: bool = True,
) -> str:
    """
    Hybrid search: topic summary + vector + lexical/symbol signals + optional rerank.
    Call BEFORE editing code when the task may depend on past decisions or bugfixes.
    """
    topic_list = [t.strip() for t in topics.split(",") if t.strip()] if topics else None
    result = search_memories(
        query,
        limit=limit,
        project=project,
        topics=topic_list,
        kind=kind,
        symbol=symbol,
        hybrid=use_hybrid,
        rerank=use_rerank,
    )
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def memory_save(content: str, metadata_json: str = "{}") -> str:
    """Persist a technical fact after completing a non-trivial task."""
    result = save_memory(content, metadata_json)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def memory_consolidate(project: str, topic: str) -> str:
    """Merge memories for project+topic into an active topic summary (Tier-3 light)."""
    result = consolidate_topic(project, topic)
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def memory_graph_expand(
    project: str,
    symbol: str | None = None,
    memory_id: int | None = None,
    depth: int = 1,
    limit: int = 10,
) -> str:
    """
    Expand related memories via Neo4j (entity/symbol/file/topic graph).
    Provide symbol OR memory_id as seed.
    """
    if symbol:
        result = expand_from_symbol(project, symbol, limit=limit)
    elif memory_id is not None:
        result = expand_from_memory_ids(
            project, [memory_id], depth=depth, limit=limit
        )
    else:
        result = {"status": "error", "message": "Provide symbol or memory_id."}
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def memory_health() -> str:
    """Check Postgres, Neo4j, and embedding readiness."""
    return json.dumps(check_health(), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    mcp.run()
