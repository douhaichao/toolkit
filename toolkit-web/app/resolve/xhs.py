"""小红书链接解析：note 分享链接 → 视频直链 + 元数据。

返回 ResolvedVideo，交给 pipeline/exporter 落盘。两条路径：
  A) parse_api：配置 WXV_XHS_PARSE_API 指向第三方接口，收到 {url,title,...} 即用。
  B) 自建采集（默认）：走 app.crawler —— Playwright 注入后台维护的 cookie 打开 note 页，
     读取 __INITIAL_STATE__ / 捕获接口响应，提取视频 masterUrl。无需自己实现 x-s 签名。
"""
from __future__ import annotations

import re

import httpx

from app.resolve.resolver import ResolvedVideo, ResolveError

_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
       "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")

_SHORT_URL_RE = re.compile(r"https?://xhslink\.[a-z]+/[\w\-/]+", re.I)  # 短链 .com / .cn 两套域名
_URL_RE = re.compile(r"https?://[^\s\"']+", re.I)


def _pick_url(share_url: str) -> str:
    m = _SHORT_URL_RE.search(share_url) or _URL_RE.search(share_url)
    return m.group(0) if m else share_url.strip()


async def _parse_api_resolve(client: httpx.AsyncClient, url: str, api: str) -> ResolvedVideo:
    """走第三方解析接口（约定返回 {url,title,cover,author}）。"""
    resp = await client.get(api, params={"url": url}, headers={"User-Agent": _UA})
    if resp.status_code // 100 != 2:
        raise ResolveError(f"小红书解析接口 HTTP {resp.status_code}")
    data = resp.json() or {}
    body = data.get("data") or data
    video_url = body.get("url") or body.get("video") or body.get("play_addr")
    if not video_url:
        raise ResolveError(f"小红书解析接口未返回直链: {str(data)[:200]}")
    return ResolvedVideo(
        url=video_url,
        export_id=str(body.get("note_id") or body.get("id") or url),
        title=body.get("title") or body.get("desc") or "",
        cover=body.get("cover") or "",
        nickname=body.get("author") or body.get("nickname") or "",
        raw=data,
    )


async def resolve(share_url: str) -> ResolvedVideo:
    """优先第三方解析接口（若配置）；否则走自建 Playwright 浏览器采集。"""
    from app.core import settings_store as store
    api = store.get_str("xhs_parse_api").strip()
    if api:
        url = _pick_url(share_url)
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, trust_env=False) as client:
            return await _parse_api_resolve(client, url, api)
    from app.crawler.collector import collect
    return await collect("xhs", share_url)
