"""Request-scoped UI translations; never translate business data or model prompts.

Callers without Accept-Language retain Chinese for desktop/mobile compatibility.
Only approved literal messages and templates are translated, with unknown provider
messages preserved verbatim. Locale never changes entitlement or billing decisions.
"""
from contextvars import ContextVar
import json
from pathlib import Path
import re

current_locale: ContextVar[str] = ContextVar("ui_locale", default="zh-CN")
_CATALOG_PATH = Path(__file__).with_name("i18n_en.json")
MESSAGES = json.loads(_CATALOG_PATH.read_text(encoding="utf-8")) if _CATALOG_PATH.exists() else {}

_TEMPLATE_PATH = Path(__file__).with_name("i18n_templates_en.json")
TEMPLATES = json.loads(_TEMPLATE_PATH.read_text(encoding="utf-8")) if _TEMPLATE_PATH.exists() else {}
_TEMPLATE_PATTERNS = []
for original, english in TEMPLATES.items():
    parts = re.split(r"(\{\d+\})", original)
    pattern = "".join(f"(?P<p{part[1:-1]}>.*?)" if re.fullmatch(r"\{\d+\}", part)
                      else re.escape(part) for part in parts)
    _TEMPLATE_PATTERNS.append((re.compile(pattern, re.S), english))


def negotiate_locale(header: str | None) -> str:
    if not header:
        return "zh-CN"
    preferences = []
    for index, item in enumerate(header.split(",")):
        parts = item.strip().lower().split(";")
        language, quality = parts[0].strip(), 1.0
        try:
            for option in parts[1:]:
                if option.strip().startswith("q="):
                    quality = float(option.strip()[2:])
        except ValueError:
            continue
        if language and 0 < quality <= 1:
            preferences.append((quality, -index, language))
    language = max(preferences)[2] if preferences else "en"
    return "zh-CN" if language == "zh" or language.startswith("zh-") else "en"


def translate(value: str, locale: str | None = None) -> str:
    if (locale or current_locale.get()) != "en" or not isinstance(value, str):
        return value
    if value in MESSAGES:
        return MESSAGES[value]
    if len(value) <= 32768:
        for pattern, english in _TEMPLATE_PATTERNS:
            match = pattern.fullmatch(value)
            if match:
                return re.sub(r"\{(\d+)\}", lambda item: match.group("p" + item[1]), english)
    return value


def display_name(original: str, english: str = "", fallback: str = "") -> str:
    if current_locale.get() != "en":
        return original
    if english:
        return english
    translated = translate(original)
    # Custom catalog names need an operator-authored English value; use a stable
    # identifier until one is supplied, rather than presenting Chinese as English.
    return fallback if re.search(r"[\u4e00-\u9fff]", translated) else translated


def translate_detail(detail):
    if isinstance(detail, str):
        return translate(detail)
    if isinstance(detail, list):
        return [translate_detail(item) for item in detail]
    if isinstance(detail, dict):
        # Error codes, IDs, input data and resource names are deliberately untouched.
        return {key: translate_detail(value) if key in {"detail", "message", "msg", "error"}
                else value for key, value in detail.items()}
    return detail


def translate_metadata(value):
    """Only for static, server-authored catalog metadata, never editable records."""
    if isinstance(value, list):
        return [translate_metadata(item) for item in value]
    if isinstance(value, dict):
        return {key: (translate(item) if key in {"name", "label", "desc", "note", "price_label"}
                      and isinstance(item, str) else translate_metadata(item)
                      if isinstance(item, (dict, list)) else item)
                for key, item in value.items()}
    return value


PUBLIC_RESTRICTED_COPY = re.compile(
    r"视频号|video-download|channels\.weixin\.qq\.com|weixin\.qq\.com/sph|"
    r"wechat\s*channels|weixin\s*channels", re.I)


def public_content(source: dict, locale: str | None = None) -> dict | None:
    language = locale or current_locale.get()
    title, content = source.get("title", ""), source.get("content", "")
    if language == "en":
        title = source.get("title_en") or "Information"
        content = source.get("content_en") or "An English version of this page has not been published yet."
    if PUBLIC_RESTRICTED_COPY.search(f"{title}\n{content}"):
        return None
    return {"slug": source["slug"], "title": title, "content": content}


class LocaleMiddleware:
    """Pure ASGI middleware: preserves streaming, downloads and request bodies."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        locale = negotiate_locale(headers.get(b"accept-language", b"").decode("latin-1"))
        token = current_locale.set(locale)

        async def localized_send(message):
            if message["type"] == "http.response.start":
                response_headers = list(message.get("headers", []))
                response_headers.append((b"content-language", locale.encode("ascii")))
                # Separate Vary fields combine under HTTP semantics; preserve existing values.
                response_headers.append((b"vary", b"Accept-Language"))
                message = {**message, "headers": response_headers}
            await send(message)

        try:
            await self.app(scope, receive, localized_send)
        finally:
            current_locale.reset(token)
