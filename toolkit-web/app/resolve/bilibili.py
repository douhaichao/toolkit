"""B站(哔哩哔哩)链接解析：视频页 → 单文件 mp4（标清）+ 元数据。

两条路径（与 xhs/douyin 同构）：
  A) parse_api：配置 bilibili_parse_api 指向第三方接口，收到 {url,title,cover,author} 即用（可高清）。
  B) 自建采集（默认）：走 app.crawler —— Playwright 移动 H5 页取 durl 单文件 mp4（≤720P，免音视频合并）。
高清(1080P+/DASH) 需第三方接口，或后续引入 ffmpeg 合并（本管线暂不支持）。
"""
from __future__ import annotations

import re

import httpx

from app.resolve.resolver import ResolvedVideo, ResolveError

_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
       "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")

_SHORT_URL_RE = re.compile(r"https?://b23\.tv/[\w\-]+", re.I)
_URL_RE = re.compile(r"https?://[^\s\"']+", re.I)


def _pick_url(share_url: str) -> str:
    m = _SHORT_URL_RE.search(share_url) or _URL_RE.search(share_url)
    return m.group(0) if m else share_url.strip()


async def _parse_api_resolve(client: httpx.AsyncClient, url: str, api: str) -> ResolvedVideo:
    """走第三方解析接口（约定返回 {url,title,cover,author}）。"""
    resp = await client.get(api, params={"url": url}, headers={"User-Agent": _UA})
    if resp.status_code // 100 != 2:
        raise ResolveError(f"B站解析接口 HTTP {resp.status_code}")
    data = resp.json() or {}
    body = data.get("data") or data
    video_url = body.get("url") or body.get("video") or body.get("play_addr")
    if not video_url:
        raise ResolveError(f"B站解析接口未返回直链: {str(data)[:200]}")
    return ResolvedVideo(
        url=video_url,
        export_id=str(body.get("bvid") or body.get("id") or url),
        title=body.get("title") or body.get("desc") or "",
        cover=body.get("cover") or "",
        nickname=body.get("author") or body.get("nickname") or "",
        raw=data,
    )


async def resolve(share_url: str) -> ResolvedVideo:
    """解析优先级：第三方接口（若配置）→ 自建轻量 API 快路径 → Playwright 浏览器采集兜底。

    轻量快路径（app.crawler.light）用 B站公开 view+playurl 接口取 durl 单文件 mp4，约 1~2 秒、
    不启动浏览器；仅 DASH / 接口异常时回落浏览器采集。
    """
    from app.core import settings_store as store
    api = store.get_str("bilibili_parse_api").strip()
    if api:
        url = _pick_url(share_url)
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, trust_env=False) as client:
            return await _parse_api_resolve(client, url, api)
    # 自建轻量快路径；失败回落浏览器采集
    from app.crawler import light
    try:
        return await light.resolve_bilibili(share_url)
    except ResolveError:
        pass
    from app.crawler.collector import collect
    return await collect("bilibili", share_url)
