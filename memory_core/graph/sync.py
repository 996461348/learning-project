"""Sync Postgres memories into Neo4j on save."""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from memory_core.graph.client import get_driver, is_graph_enabled, neo4j_available
from memory_core.graph.normalize import canonical_name, parse_file_ref

logger = logging.getLogger(__name__)

_UPSERT = """
MERGE (p:Project {name: $project})
MERGE (m:Memory {id: $memory_id})
SET m.kind = $kind, m.source = $source, m.updated_at = datetime()
MERGE (p)-[:HAS_MEMORY]->(m)
WITH m
OPTIONAL MATCH (m)-[r:MENTIONS|DEFINED_IN]->()
DELETE r
"""


def sync_memory_to_graph(memory_id: int, metadata: Dict[str, Any]) -> Dict[str, Any]:
    if not is_graph_enabled():
        return {"status": "skipped", "reason": "GRAPH_ENABLED=false"}
    if not neo4j_available():
        return {"status": "skipped", "reason": "neo4j unreachable"}

    project = metadata.get("project")
    if not project:
        return {"status": "skipped", "reason": "no project in metadata"}

    kind = metadata.get("kind") or ""
    source = metadata.get("source") or ""
    entities = _unique(metadata.get("entities"))
    symbols = _unique(metadata.get("symbols"))
    topics = _unique(metadata.get("topics"))
    files = _unique_files(metadata.get("refs"))

    try:
        driver = get_driver()
        with driver.session() as session:
            session.run(
                _UPSERT,
                project=project,
                memory_id=int(memory_id),
                kind=kind,
                source=source,
            )
            for name in entities:
                session.run(
                    """
                    MERGE (e:Entity {project: $project, name: $name})
                    WITH e
                    MATCH (m:Memory {id: $memory_id})
                    MERGE (m)-[:MENTIONS]->(e)
                    """,
                    project=project,
                    name=canonical_name(name) or name,
                    memory_id=int(memory_id),
                )
            for name in symbols:
                cname = canonical_name(name) or name
                session.run(
                    """
                    MERGE (s:Symbol {project: $project, name: $name})
                    WITH s
                    MATCH (m:Memory {id: $memory_id})
                    MERGE (m)-[:MENTIONS]->(s)
                    """,
                    project=project,
                    name=cname,
                    memory_id=int(memory_id),
                )
            for path in files:
                session.run(
                    """
                    MERGE (f:File {project: $project, path: $path})
                    WITH f
                    MATCH (m:Memory {id: $memory_id})
                    MERGE (m)-[:MENTIONS]->(f)
                    """,
                    project=project,
                    path=path,
                    memory_id=int(memory_id),
                )
            for sym in symbols:
                cname = canonical_name(sym) or sym
                for path in files:
                    session.run(
                        """
                        MATCH (s:Symbol {project: $project, name: $sym})
                        MATCH (f:File {project: $project, path: $path})
                        MERGE (s)-[:DEFINED_IN]->(f)
                        """,
                        project=project,
                        sym=cname,
                        path=path,
                    )
            for topic in topics:
                session.run(
                    """
                    MERGE (t:Topic {project: $project, name: $name})
                    WITH t
                    MATCH (m:Memory {id: $memory_id})
                    MERGE (m)-[:MENTIONS]->(t)
                    """,
                    project=project,
                    name=topic,
                    memory_id=int(memory_id),
                )
        return {
            "status": "success",
            "nodes": {
                "entities": len(entities),
                "symbols": len(symbols),
                "files": len(files),
                "topics": len(topics),
            },
        }
    except Exception as e:
        logger.exception("sync_memory_to_graph failed")
        return {"status": "error", "message": str(e)}


def _unique(items: Any) -> List[str]:
    if not items:
        return []
    seen = set()
    out = []
    for x in items:
        if not x:
            continue
        s = str(x).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
    return out


def _unique_files(refs: Any) -> List[str]:
    paths = []
    seen = set()
    for ref in refs or []:
        p = parse_file_ref(str(ref))
        if p and p not in seen:
            seen.add(p)
            paths.append(p)
    return paths
