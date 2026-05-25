"""Unified embedding — in-process (fastembed) or OpenAI-compatible gateway."""

from __future__ import annotations

import hashlib
import logging
import math
import re
from typing import List, Optional

import httpx

from memory_core.config import (
    EMBED_API_BASE,
    EMBED_API_KEY,
    EMBED_MODEL,
    EMBEDDER_MODE,
    EMBEDDER_URL,
    EMBED_DIM,
    FASTEMBED_MODEL,
)
from memory_core.exceptions import EmbeddingError

logger = logging.getLogger(__name__)

_local_model = None


def _get_local_model():
    global _local_model
    if _local_model is None:
        from fastembed import TextEmbedding

        _local_model = TextEmbedding(model_name=FASTEMBED_MODEL)
        logger.info("Loaded fastembed model: %s", FASTEMBED_MODEL)
    return _local_model


def embed_text(text: str) -> Optional[List[float]]:
    if not text or not text.strip():
        return None
    if EMBEDDER_MODE == "gateway":
        vec = _embed_via_gateway(text)
    elif EMBEDDER_MODE == "api":
        vec = _embed_via_api(text)
    elif EMBEDDER_MODE == "hash":
        vec = _embed_hash(text)
    else:
        vec = _embed_local(text)
    if vec is None:
        return None
    if len(vec) != EMBED_DIM:
        raise EmbeddingError(
            f"Expected {EMBED_DIM}-dim embedding, got {len(vec)}. "
            "Set EMBED_DIM to match your model."
        )
    return vec


def _embed_local(text: str) -> Optional[List[float]]:
    try:
        model = _get_local_model()
        vectors = list(model.embed([text]))
        if not vectors:
            return None
        vec = vectors[0]
        return vec.tolist() if hasattr(vec, "tolist") else list(vec)
    except EmbeddingError:
        raise
    except Exception as e:
        logger.warning("Local embedding failed: %s", e)
        return None


def _embed_via_gateway(text: str) -> Optional[List[float]]:
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                EMBEDDER_URL,
                json={"input": text, "model": "bge-m3"},
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
    except Exception as e:
        logger.warning("Gateway embedding failed: %s", e)
        return None


def _embed_via_api(text: str) -> Optional[List[float]]:
    if not EMBED_API_KEY:
        logger.warning("EMBED_API_KEY is not set")
        return None
    try:
        url = EMBED_API_BASE.rstrip("/") + "/embeddings"
        headers = {"Authorization": f"Bearer {EMBED_API_KEY}"}
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                url,
                headers=headers,
                json={"input": text, "model": EMBED_MODEL},
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
    except Exception as e:
        logger.warning("API embedding failed: %s", e)
        return None


def _embed_hash(text: str) -> List[float]:
    """Deterministic 1024-dim smoke-test embedding.

    This is not a semantic model. It exists so local end-to-end validation can
    exercise Postgres, pgvector, MCP, CLI, filters, and idempotency without
    downloading a large model.
    """
    vec = [0.0] * EMBED_DIM
    normalized = text.lower()
    tokens = re.findall(r"[a-z0-9_]+", normalized)
    chars = [ch for ch in normalized if not ch.isspace()]
    features = tokens + chars
    if len(chars) >= 2:
        features.extend("".join(chars[i : i + 2]) for i in range(len(chars) - 1))

    for feature in features:
        digest = hashlib.sha256(feature.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "big") % EMBED_DIM
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        return vec
    return [x / norm for x in vec]


def vector_to_pg(embedding: List[float]) -> str:
    return "[" + ",".join(str(float(x)) for x in embedding) + "]"
