"""平台凭证读取：统一从数据库取（后台维护），元宝保留 .env 兜底。

采集/解析层通过本模块拿 cookie，不直接读 settings，便于后台热更新。
"""
from __future__ import annotations

import json
from typing import Optional

from app.core.config import settings
from app.core.db import get_session, get_platform_cookie


def get_cookie(platform: str) -> str:
    """返回该平台的 Cookie 头字符串；无则空串。元宝在 DB 为空时回落 .env。"""
    with get_session() as s:
        row = get_platform_cookie(s, platform)
        cookie = (row.cookie.strip() if row and row.cookie else "")
    if not cookie and platform == "yuanbao":
        cookie = settings.yuanbao_cookie or ""
    return cookie


def get_storage_state(platform: str) -> Optional[dict]:
    """返回该平台的 Playwright storage_state（dict）；无或非法则 None。"""
    with get_session() as s:
        row = get_platform_cookie(s, platform)
        raw = (row.storage_state.strip() if row and row.storage_state else "")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:  # noqa: BLE001
        return None


def has_credentials(platform: str) -> bool:
    return bool(get_cookie(platform)) or bool(get_storage_state(platform))
