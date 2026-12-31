"""Only metadata is included. No private media is distributed."""
from __future__ import annotations

import httpx

VERSION = "v1"

# Exclude assets pending distribution rights and integrity review.
CATALOG = {}


def all_rows() -> list[dict]:
    """Return independent views so consumers cannot modify the trusted catalog."""
    return [{**row, "meta": dict(row["meta"])} for row in CATALOG.values()]


def resolve(identifier: str, version: str) -> dict | None:
    row = CATALOG.get((identifier, version))
    return {**row, "meta": dict(row["meta"])} if row else None


def is_available(row: dict) -> bool:
    """Fail closed if the fixed OSS object is missing or is no longer expected media."""
    try:
        response = httpx.head(row["url"], timeout=5.0, follow_redirects=False)
    except httpx.HTTPError:
        return False
    expected_type = "image/png" if row["kind"] == "portrait" else "video/mp4"
    actual_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if response.status_code != 200 or actual_type != expected_type:
        return False
    try:
        length = int(response.headers.get("content-length", "0"))
    except ValueError:
        return False
    if length <= 0:
        return False
    # Each version is pinned to verified byte count; replacement needs a new version.
    return length == row["size"]
