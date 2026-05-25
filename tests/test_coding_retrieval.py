import json
from pathlib import Path

from memory_core import save_memory, search_memories
from memory_core.db import ensure_schema

from conftest import requires_pg

CORPUS = Path(__file__).parent / "fixtures" / "coding_corpus.jsonl"


@requires_pg
def test_coding_corpus_recall(uniform_embedding):
    ensure_schema()
    entries = [json.loads(line) for line in CORPUS.read_text(encoding="utf-8").splitlines() if line.strip()]

    for e in entries:
        save_memory(e["content"], e["metadata"])

    hits = sum(
        1
        for e in entries
        if any(
            e["content"][:25] in r["content"]
            for r in search_memories(
                e["query"], limit=5, project=e["metadata"]["project"]
            ).get("results", [])
        )
    )
    assert hits >= len(entries) * 0.6
