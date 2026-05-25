"""Neo4j driver (方案 B)."""

from __future__ import annotations

import logging
from typing import Any, Optional

from memory_core.config import (
    GRAPH_ENABLED,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USER,
)

logger = logging.getLogger(__name__)

_driver: Any = None
_available: Optional[bool] = None


def is_graph_enabled() -> bool:
    return GRAPH_ENABLED


def get_driver() -> Any:
    global _driver
    if _driver is None:
        from neo4j import GraphDatabase

        _driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USER, NEO4J_PASSWORD),
        )
    return _driver


def neo4j_available() -> bool:
    """Probe connectivity once per process."""
    global _available
    if not GRAPH_ENABLED:
        return False
    if _available is not None:
        return _available
    try:
        get_driver().verify_connectivity()
        _available = True
    except Exception as e:
        logger.warning("Neo4j unavailable: %s", e)
        _available = False
    return _available


def reset_availability_cache() -> None:
    global _available
    _available = None


def close_driver() -> None:
    global _driver, _available
    if _driver is not None:
        _driver.close()
        _driver = None
    _available = None
