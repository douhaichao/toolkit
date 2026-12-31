"""TikTok 链接解析：分享链接 → 无水印视频直链 + 元数据。

两条路径（与 douyin/kuaishou 同构）：
  A) parse_api：配置 tiktok_parse_api 指向第三方接口，收到 {url,title,cover,author} 即用。
  B) 自建采集（默认）：走 app.crawler —— Playwright 注入后台维护的 cookie 打开真实作品页，
     读取 window.__UNIVERSAL_DATA_FOR_REHYDRATION__ / SIGI_STATE，或捕获页面自身接口响应，
     提取 video.playAddr（无水印）。注意：TikTok 为海外站点，服务器需具备访问 tiktok.com 的网络环境。
"""
from __future__ import annotations

import re

import httpx

from app.resolve.resolver import ResolvedVideo, ResolveError

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")

_SHORT_URL_RE = re.compile(r"https?://(?:vm|vt)\.tiktok\.com/[\w\-]+", re.I)
_URL_RE = re.compile(r"https?://[^\s\"']+", re.I)


def _pick_url(share_url: str) -> str:
    """从可能夹带文案的分享内容里取出链接。"""
    m = _SHORT_URL_RE.search(share_url) or _URL_RE.search(share_url)
    return m.group(0) if m else share_url.strip()


async def _parse_api_resolve(client: httpx.AsyncClient, url: str, api: str) -> ResolvedVideo:
    """走第三方去水印接口（约定返回 {url,title,cover,author}）。"""
    resp = await client.get(api, params={"url": url}, headers={"User-Agent": _UA})
    if resp.status_code // 100 != 2:
        raise ResolveError(f"TikTok 解析接口 HTTP {resp.status_code}")
    data = resp.json() or {}
    body = data.get("data") or data
    video_url = body.get("url") or body.get("video") or body.get("play_addr") or body.get("playAddr")
    if not video_url:
        raise ResolveError(f"TikTok 解析接口未返回直链: {str(data)[:200]}")
    return ResolvedVideo(
        url=video_url,
        export_id=str(body.get("aweme_id") or body.get("id") or url),
        title=body.get("title") or body.get("desc") or "",
        cover=body.get("cover") or "",
        nickname=body.get("author") or body.get("nickname") or "",
        raw=data,
    )


async def resolve(share_url: str) -> ResolvedVideo:
    """优先第三方解析接口（若配置）；否则走自建 Playwright 采集。"""
    from app.core import settings_store as store
    api = store.get_str("tiktok_parse_api").strip()
    if api:
        url = _pick_url(share_url)
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, trust_env=False) as client:
            return await _parse_api_resolve(client, url, api)
    from app.crawler.collector import collect
    return await collect("tiktok", share_url)
