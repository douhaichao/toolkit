"""抖音链接解析：分享链接 → 无水印视频直链 + 元数据。

返回 ResolvedVideo，交给 pipeline/exporter 落盘。两条路径：
  A) parse_api：配置 WXV_DOUYIN_PARSE_API 指向第三方接口，收到 {url,title,...} 即用。
  B) 自建采集（默认）：走 app.crawler —— Playwright 注入后台维护的 cookie 打开真实页面，
     捕获页面自身的已签名接口响应，提取 play_addr（去水印）。无需自己实现 a_bogus 签名。
"""
from __future__ import annotations

import re

import httpx

from app.resolve.resolver import ResolvedVideo, ResolveError

_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
       "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")

_SHORT_URL_RE = re.compile(r"https?://v\.douyin\.com/[\w\-]+", re.I)
_URL_RE = re.compile(r"https?://[^\s\"']+", re.I)


def _pick_url(share_url: str) -> str:
    """从可能夹带文案的分享内容里取出链接。"""
    m = _SHORT_URL_RE.search(share_url) or _URL_RE.search(share_url)
    return m.group(0) if m else share_url.strip()


async def _parse_api_resolve(client: httpx.AsyncClient, url: str, api: str) -> ResolvedVideo:
    """走第三方去水印接口（约定返回 {url,title,cover,author}）。"""
    resp = await client.get(api, params={"url": url}, headers={"User-Agent": _UA})
    if resp.status_code // 100 != 2:
        raise ResolveError(f"抖音解析接口 HTTP {resp.status_code}")
    data = resp.json() or {}
    body = data.get("data") or data
    video_url = body.get("url") or body.get("video") or body.get("play_addr")
    if not video_url:
        raise ResolveError(f"抖音解析接口未返回直链: {str(data)[:200]}")
    return ResolvedVideo(
        url=video_url,
        export_id=str(body.get("aweme_id") or body.get("id") or url),
        title=body.get("title") or body.get("desc") or "",
        cover=body.get("cover") or "",
        nickname=body.get("author") or body.get("nickname") or "",
        raw=data,
    )


async def resolve(share_url: str) -> ResolvedVideo:
    """解析优先级：第三方接口（若配置）→ 自建轻量 HTTP 快路径 → Playwright 浏览器采集兜底。

    轻量快路径（app.crawler.light）一次 httpx 请求即拿到作品数据，比浏览器采集快约 5 倍、
    不占 Chromium 内存；拿不到时（改版/风控）自动回落浏览器采集，成功率不降低。
    """
    from app.core import settings_store as store
    api = store.get_str("douyin_parse_api").strip()
    if api:
        url = _pick_url(share_url)
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, trust_env=False) as client:
            return await _parse_api_resolve(client, url, api)
    # 自建轻量快路径；失败回落浏览器采集
    from app.crawler import light
    try:
        return await light.resolve_douyin(share_url)
    except ResolveError:
        pass
    from app.crawler.collector import collect
    return await collect("douyin", share_url)
