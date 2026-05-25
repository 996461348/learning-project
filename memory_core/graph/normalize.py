"""Canonical names for graph nodes (entity_aliases light)."""

from __future__ import annotations

import re


def canonical_name(value: str) -> str:
    if not value or not str(value).strip():
        return ""
    s = str(value).strip()
    # JwtService.verify -> jwtservice.verify for matching; keep dots for symbols
    if "." in s and "/" not in s:
        return s.lower()
    return re.sub(r"\s+", " ", s).lower()


def parse_file_ref(ref: str) -> str | None:
    """src/auth/jwt.py#L42 -> src/auth/jwt.py"""
    if not ref:
        return None
    path = ref.split("#", 1)[0].strip()
    if path and ("/" in path or "\\" in path or path.endswith((".py", ".ts", ".js", ".go", ".rs"))):
        return path.replace("\\", "/")
    return path or None
