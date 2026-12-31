"""轻量 HTTP 解析（快路径）：不启动浏览器，直接请求平台分享页/接口提取直链。

相比 Playwright 浏览器采集（app.crawler.collector）：一次 httpx 请求即可拿到作品数据，
快约 5 倍、不占用 Chromium 内存，且走另一条接口通道（抗风控角度更优）。
仅覆盖已实测可行的平台；拿不到数据时抛 ResolveError，由上层 resolve() 回落到浏览器采集。
"""
from __future__ import annotations

import json
from typing import Optional

import httpx

from app.core.cookies import get_cookie
from app.crawler import extractors, urlparser
from app.resolve.resolver import ResolvedVideo, ResolveError

_UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
              "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")
_UA_PC = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")


def _extract_json_assign(html: str, marker: str) -> Optional[dict]:
    """从 HTML 里取 `marker = {...}` 之后首个 JSON 对象。

    用花括号配平截取（容忍对象后面还接着别的脚本），失败返回 None。
    """
    idx = html.find(marker)
    if idx < 0:
        return None
    start = html.find("{", idx)
    if start < 0:
        return None
    depth = 0
    for i in range(start, len(html)):
        ch = html[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(html[start:i + 1])
                except Exception:  # noqa: BLE001
                    return None
    return None


def _dewatermark_douyin(url: str) -> str:
    """抖音去水印：playwm 源替换为 play 源（实测得到无水印 mp4）。"""
    return url.replace("/playwm/", "/play/").replace("/playwm?", "/play?")


async def resolve_douyin(share_url: str) -> ResolvedVideo:
    """抖音快路径：请求 iesdouyin 分享页 → 解析 window._ROUTER_DATA → 复用 extract_douyin。

    拿不到作品数据（改版 / 风控拦截页 / 无 id）时抛 ResolveError，交上层回落浏览器采集。
    """
    info = await urlparser.parse(share_url)
    if info.platform and info.platform != "douyin":
        raise ResolveError("非抖音链接")
    rid = info.resource_id
    if not rid:
        raise ResolveError("未从链接解析出作品 id")

    headers = {"User-Agent": _UA_MOBILE, "Referer": "https://www.douyin.com/"}
    cookie = get_cookie("douyin")
    if cookie:
        headers["Cookie"] = cookie
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, trust_env=False) as c:
        resp = await c.get(f"https://www.iesdouyin.com/share/video/{rid}/", headers=headers)
    if resp.status_code // 100 != 2:
        raise ResolveError(f"抖音分享页 HTTP {resp.status_code}")

    data = _extract_json_assign(resp.text, "window._ROUTER_DATA")
    if not data:
        raise ResolveError("分享页未包含作品数据（可能改版或被风控）")

    media = extractors.extract_douyin([data], rid)
    if not media or (not media.get("url") and not media.get("images")):
        raise ResolveError("未从分享页提取到视频直链")
    if not media.get("url") and media.get("images"):
        # 图文作品：与浏览器路径保持一致，交由上层判定
        return ResolvedVideo(url="", export_id=rid, title=media.get("title") or "",
                             nickname=media.get("nickname") or "",
                             images=media.get("images"), raw={"via": "light"})

    return ResolvedVideo(
        url=_dewatermark_douyin(media["url"]),
        export_id=rid,
        title=media.get("title") or "",
        cover=media.get("cover") or "",
        nickname=media.get("nickname") or "",
        images=media.get("images") or None,
        raw={"via": "light"},
    )


async def resolve_bilibili(share_url: str) -> ResolvedVideo:
    """B站快路径：公开 API view + playurl，取 durl 单文件 mp4（≤720P，免 DASH 合并）。

    与浏览器路径同策略：只取 durl 单文件（本下载管线不合并音视频）；仅返回 DASH 时抛
    ResolveError → 上层回落浏览器 / 提示配 bilibili_parse_api 取高清。cookie 可选（含
    SESSDATA 可解锁更高清晰度）。
    """
    info = await urlparser.parse(share_url)
    if info.platform and info.platform != "bilibili":
        raise ResolveError("非B站链接")
    vid = info.resource_id  # BVxxxx 或 avNNN
    if not vid:
        raise ResolveError("未从链接解析出 BV/av 号")
    if any(k in (info.real_url or share_url) for k in ("/bangumi/", "/cheese/")):
        raise ResolveError("B站番剧/课程暂不支持，仅支持普通投稿视频（BV/av 链接）")

    headers = {"User-Agent": _UA_PC, "Referer": "https://www.bilibili.com/"}
    cookie = get_cookie("bilibili")
    if cookie:
        headers["Cookie"] = cookie
    view_params = {"aid": vid[2:]} if vid.lower().startswith("av") else {"bvid": vid}

    async with httpx.AsyncClient(timeout=15, follow_redirects=True, trust_env=False) as c:
        rv = await c.get("https://api.bilibili.com/x/web-interface/view",
                         params=view_params, headers=headers)
        vj = rv.json() or {}
        if vj.get("code") != 0:
            raise ResolveError(f"B站 view 接口 code={vj.get('code')} {vj.get('message', '')}")
        vdata = vj.get("data") or {}
        cid = vdata.get("cid")
        real_bvid = vdata.get("bvid") or vid
        if not cid:
            raise ResolveError("B站 view 未返回 cid")
        rp = await c.get("https://api.bilibili.com/x/player/playurl",
                         params={"bvid": real_bvid, "cid": cid, "qn": 64,
                                 "fnval": 1, "platform": "html5"}, headers=headers)
        pj = rp.json() or {}
        if pj.get("code") != 0:
            raise ResolveError(f"B站 playurl 接口 code={pj.get('code')} {pj.get('message', '')}")
        durl = (pj.get("data") or {}).get("durl") or []

    if not durl:
        raise ResolveError("B站仅返回 DASH 分离流，无单文件 mp4（可配 bilibili_parse_api 取高清）")
    first = durl[0]
    url = first.get("url") or (first.get("backup_url") or [None])[0]
    if not url:
        raise ResolveError("B站未取到视频直链")
    return ResolvedVideo(
        url=url,
        export_id=real_bvid,
        title=vdata.get("title") or "",
        cover=vdata.get("pic") or "",
        nickname=(vdata.get("owner") or {}).get("name") or "",
        raw={"via": "light"},
    )
