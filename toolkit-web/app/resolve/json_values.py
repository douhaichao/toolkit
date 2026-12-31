"""Bounded JSON traversal and normalization of public platform counters."""
from __future__ import annotations

from typing import Any, Iterator


def walk_objects(node: Any, depth: int = 0) -> Iterator[dict]:
    """Walk nested objects, limiting depth and list size for upstream payloads."""
    if depth > 12:
        return
    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from walk_objects(value, depth + 1)
    elif isinstance(node, list):
        for value in node[:200]:
            yield from walk_objects(value, depth + 1)


def to_nonnegative_int(value: Any) -> int | None:
    """Normalize counters such as 1234 or 1.2万; unavailable stays None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = int(value)
        return number if number >= 0 else None
    text = str(value).strip().replace(",", "")
    if not text:
        return None
    multiplier = 1.0
    for suffix, factor in (("万", 1e4), ("亿", 1e8), ("w", 1e4), ("W", 1e4), ("k", 1e3), ("K", 1e3)):
        if text.endswith(suffix):
            text, multiplier = text[:-len(suffix)], factor
            break
    try:
        number = int(float(text) * multiplier)
    except ValueError:
        return None
    return number if number >= 0 else None
