"""Server-only credential boundary. Never log the matching input."""
from __future__ import annotations

import base64
import json
import logging
import re
from pathlib import Path
from threading import RLock
from urllib.parse import quote, quote_plus, unquote, urlsplit

POLICY = json.loads(Path(__file__).with_name("secret_policy.json").read_text(encoding="utf-8"))
_lock = RLock()
_known: set[str] = set()
_markers: tuple[str, ...] = ()
_key = re.compile(r"\b(?:sk[-_][\w-]{15,}|LTAI[\w-]{15,})")
_nested = re.compile(r'(?i)(?:^|["\s{,])(?:api[_-]?key|access[_-]?key[_-]?secret|app[_-]?secret|private[_-]?key|builtin_\w+_key|hupijiao_secret|authorization|password)["\s]*[:=]\s*["\x27]?[^\s,"\x27}]{6,}')


def remember(value):
    global _markers
    if not isinstance(value, str) or len(value) < 6:
        return value
    with _lock:
        if value in _known:
            return value
        _known.add(value)
        raw = value.encode()
        encoded = base64.b64encode(raw).decode()
        urlsafe = base64.urlsafe_b64encode(raw).decode()
        additions = {value, quote(value, safe=""), quote_plus(value), encoded,
                     encoded.rstrip("="), urlsafe, urlsafe.rstrip("="), raw.hex(),
                     json.dumps(value, ensure_ascii=True)[1:-1]}
        _markers = tuple(set(_markers).union(s for s in additions if s))
    return value


def initialize(settings):
    for name in POLICY["sensitive"]:
        value = getattr(settings, name, "")
        remember(value)
        if name in ("database_url", "redis_url") and value:
            try:
                remember(unquote(urlsplit(value).password or ""))
            except ValueError:
                raise RuntimeError("Invalid connection configuration") from None
    previous = logging.getLogRecordFactory()
    def factory(*args, **kwargs):
        record = previous(*args, **kwargs)
        try:
            rejected = unsafe(record.getMessage(), nested=True)
            if record.exc_info:
                rejected = rejected or unsafe(logging.Formatter().formatException(record.exc_info), nested=True)
        except Exception:
            rejected = True
        if rejected:
            record.msg, record.args, record.exc_info, record.exc_text = "[redacted]", (), None, None
        return record
    logging.setLogRecordFactory(factory)


def unsafe(text: str, *, nested=False) -> bool:
    if _key.search(text) or (nested and _nested.search(text)):
        return True
    return any(marker in text for marker in _markers)


def safe_json(response):
    payload = response.json()
    if unsafe(json.dumps(payload, ensure_ascii=False)):
        raise ValueError("Unsafe upstream response")
    return payload


def model_url(url: str) -> str:
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc not in POLICY["model_hosts"]
            and not re.fullmatch(r"[a-zA-Z0-9_-]+\.cn-beijing\.maas\.aliyuncs\.com", parts.netloc)):
        raise ValueError("Invalid model endpoint")
    return url


class CredentialBoundary:
    """Check structured responses including errors and provider echoes before sending."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        pending = None
        rejected = False
        parts = []
        size = 0

        async def block():
            nonlocal rejected
            rejected = True
            await send({"type": "http.response.start", "status": 502,
                        "headers": [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]})
            await send({"type": "http.response.body", "body": b'{"detail":"Invalid upstream response"}'})

        async def guarded(event):
            nonlocal pending, size
            if rejected:
                return
            if event["type"] == "http.response.start":
                headers = event.get("headers", [])
                if any(unsafe(value.decode("latin1")) for _, value in headers):
                    return await block()
                mime = dict(headers).get(b"content-type", b"").lower().split(b";")[0]
                if b"json" in mime or mime in (b"text/plain", b"application/xml", b"text/xml"):
                    pending = event
                    return
            elif event["type"] == "http.response.body" and pending is not None:
                chunk = event.get("body", b"")
                size += len(chunk)
                if size > 64 * 1024 * 1024:
                    return await block()
                parts.append(chunk)
                if event.get("more_body"):
                    return
                body = b"".join(parts)
                text = body.decode("utf-8", errors="replace")
                if unsafe(text):
                    return await block()
                if b"json" in dict(pending.get("headers", [])).get(b"content-type", b""):
                    try:
                        normalized = json.dumps(json.loads(text), ensure_ascii=False)
                    except (ValueError, RecursionError):
                        normalized = text
                    if unsafe(normalized):
                        return await block()
                await send(pending)
                pending = None
                return await send({"type": "http.response.body", "body": body})
            await send(event)

        await self.app(scope, receive, guarded)
