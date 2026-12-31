"""Extractor：从捕获的 JSON / 页面初始状态提取统一媒体信息（设计方案 §3.6）。

平台字段路径会随版本变化，因此这里用「深度遍历 + 关键字兜底」而非写死路径。
输出统一交给 ResolvedVideo。
"""
from __future__ import annotations

from typing import Any, Iterator, Optional


def _walk(obj: Any) -> Iterator[Any]:
    """深度遍历所有 dict / list 节点（含自身）。"""
    stack = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, dict):
            yield cur
            stack.extend(cur.values())
        elif isinstance(cur, list):
            stack.extend(cur)


_URL_KEYS = ("url_list", "urlList", "url", "urlDefault", "url_default",
             "master_url", "masterUrl", "src", "backup_url", "backupUrls")


def _url_from_list(v: Any) -> str:
    """从 url_list / urlList / url 等各种结构里取第一个 http(s) 地址（含协议相对 //）。"""
    if isinstance(v, str):
        if v.startswith("http"):
            return v
        if v.startswith("//"):
            return "https:" + v
        return ""
    if isinstance(v, list):
        for it in v:
            u = _url_from_list(it)
            if u:
                return u
    if isinstance(v, dict):
        for key in _URL_KEYS:            # 先看已知字段名
            if key in v:
                u = _url_from_list(v[key])
                if u:
                    return u
        for val in v.values():           # 再兜底遍历所有值
            u = _url_from_list(val)
            if u:
                return u
    return ""


def _https(u: str) -> str:
    if u.startswith("//"):
        return "https:" + u
    return u.replace("http://", "https://") if u.startswith("http://") else u


# ---------------- 抖音 ----------------
def extract_douyin(sources: list[dict], resource_id: str) -> Optional[dict]:
    """在若干 JSON 源里找 aweme 详情，提取无水印视频 / 图集。"""
    best = None
    for src in sources:
        for node in _walk(src):
            if not isinstance(node, dict):
                continue
            is_aweme = "aweme_id" in node or "awemeId" in node
            video = node.get("video") if isinstance(node.get("video"), dict) else None
            desc = node.get("desc") or node.get("title") or ""
            author = node.get("author") or {}
            nickname = author.get("nickname") if isinstance(author, dict) else ""
            hit = str(node.get("aweme_id") or node.get("awemeId") or "") == str(resource_id)
            # 视频对象：含 play_addr / playApi 且有 url_list
            if video:
                pa = video.get("play_addr") or video.get("playAddr") or video.get("playApi")
                url = _url_from_list(pa) or _url_from_list(video.get("bit_rate"))
                if url:
                    cover = _url_from_list(video.get("cover") or video.get("origin_cover"))
                    cand = {"url": _https(url), "title": desc, "nickname": nickname or "",
                            "cover": _https(cover), "images": _douyin_images(node)}
                    if hit:
                        return cand
                    best = best or cand
                    continue
            # 图文作品（无视频）：收集图片
            if is_aweme:
                images = _douyin_images(node)
                if images:
                    cand = {"url": "", "title": desc, "nickname": nickname or "",
                            "cover": "", "images": images}
                    if hit:
                        return cand
                    best = best or cand
    return best


def _douyin_images(node: dict) -> list[str]:
    imgs = node.get("images")
    out: list[str] = []
    if isinstance(imgs, list):
        for it in imgs:
            u = _url_from_list(it.get("url_list") if isinstance(it, dict) else it)
            if u:
                out.append(_https(u))
    return out


# ---------------- 小红书 ----------------
def extract_xhs(sources: list[dict], resource_id: str) -> Optional[dict]:
    """在初始状态 / JSON 里找 note 详情，提取视频 masterUrl 或图集。"""
    best = None
    for src in sources:
        for node in _walk(src):
            if not isinstance(node, dict):
                continue
            # 视频：note.video.media.stream.h264[].masterUrl
            video = node.get("video") if isinstance(node.get("video"), dict) else None
            if video:
                url = _xhs_video_url(video)
                if url:
                    title = node.get("title") or node.get("desc") or ""
                    user = node.get("user") or {}
                    nickname = user.get("nickname") or user.get("nickName") if isinstance(user, dict) else ""
                    cand = {"url": _https(url), "title": title, "nickname": nickname or "",
                            "cover": "", "images": []}
                    if str(node.get("noteId") or node.get("note_id") or node.get("id") or "") == str(resource_id):
                        return cand
                    best = best or cand
            # 图文：imageList
            if not best:
                images = _xhs_images(node.get("imageList") or node.get("image_list"))
                if images:
                    title = node.get("title") or node.get("desc") or ""
                    best = {"url": "", "title": title, "nickname": "", "cover": "", "images": images}
    return best


def _xhs_video_url(video: dict) -> str:
    for node in _walk(video):
        if isinstance(node, dict):
            for key in ("masterUrl", "master_url", "backupUrls", "backup_urls"):
                if key in node:
                    u = _url_from_list(node[key])
                    if u:
                        return u
    return ""


def _xhs_images(image_list: Any) -> list[str]:
    out: list[str] = []
    if isinstance(image_list, list):
        for it in image_list:
            if isinstance(it, dict):
                u = _url_from_list(it.get("urlDefault") or it.get("url_default")
                                   or it.get("url") or it.get("infoList"))
                if u:
                    out.append(_https(u))
    return out


# ---------------- B站 ----------------
def _bili_meta(sources: list[dict]) -> tuple[str, str, str]:
    """从 __INITIAL_STATE__ 的 videoData 取 标题/作者/封面。"""
    for src in sources:
        for node in _walk(src):
            if isinstance(node, dict) and ("bvid" in node or "aid" in node) and node.get("title"):
                owner = node.get("owner") if isinstance(node.get("owner"), dict) else {}
                return (node.get("title") or "", owner.get("name") or "", node.get("pic") or "")
    return "", "", ""


def extract_bilibili(sources: list[dict], resource_id: str) -> Optional[dict]:
    """优先取 durl 单文件 mp4（H5 旁路，免音视频合并，≤720P）。

    DASH 分离流(dash.video/audio)本下载管线无法合并，故只取 durl；若整段仅有 DASH，
    返回 None → 上层提示（可配置 bilibili_parse_api 走第三方拿高清）。
    """
    title, nickname, cover = _bili_meta(sources)
    for src in sources:
        for node in _walk(src):
            if not isinstance(node, dict):
                continue
            durl = node.get("durl")
            if isinstance(durl, list) and durl and isinstance(durl[0], dict):
                u = _url_from_list(durl[0].get("url") or durl[0].get("backup_url")
                                   or durl[0].get("backupUrl"))
                if u:
                    return {"url": _https(u), "title": title, "nickname": nickname,
                            "cover": _https(cover), "images": []}
    return None


# ---------------- 快手 ----------------
def extract_kuaishou(sources: list[dict], resource_id: str) -> Optional[dict]:
    """优先无水印 srcNoMark，回退 photoUrl / mainMvUrls；快手多为单文件 mp4。"""
    best = None
    for src in sources:
        for node in _walk(src):
            if not isinstance(node, dict):
                continue
            u = ""
            for key in ("srcNoMark", "photoUrl"):        # 优先无水印源
                val = node.get(key)
                if isinstance(val, str) and val:
                    u = _url_from_list(val)
                    if u:
                        break
            if not u and isinstance(node.get("mainMvUrls"), list):
                u = _url_from_list(node["mainMvUrls"])
            if not u:
                continue
            user = node.get("user") if isinstance(node.get("user"), dict) else {}
            author = user.get("name") or node.get("userName") or node.get("authorName") or ""
            title = node.get("caption") or node.get("title") or ""
            cover = _url_from_list(node.get("coverUrl") or node.get("coverUrls"))
            cand = {"url": _https(u), "title": title, "nickname": author,
                    "cover": _https(cover), "images": []}
            if str(node.get("photoId") or node.get("id") or "") == str(resource_id):
                return cand
            best = best or cand
    return best


# ---------------- TikTok ----------------
def extract_tiktok(sources: list[dict], resource_id: str) -> Optional[dict]:
    """在 SIGI_STATE / __UNIVERSAL_DATA_FOR_REHYDRATION__ / 接口 JSON 里找作品详情，
    提取无水印视频 playAddr（回退 downloadAddr / bitrateInfo）。"""
    best = None
    for src in sources:
        for node in _walk(src):
            if not isinstance(node, dict):
                continue
            video = node.get("video") if isinstance(node.get("video"), dict) else None
            if not video:
                continue
            url = _tiktok_video_url(video)
            if not url:
                continue
            desc = node.get("desc") or node.get("title") or ""
            author = node.get("author") or node.get("authorInfo") or {}
            if isinstance(author, dict):
                nickname = author.get("nickname") or author.get("uniqueId") or author.get("unique_id") or ""
            elif isinstance(author, str):
                nickname = author
            else:
                nickname = ""
            cover = _url_from_list(video.get("cover") or video.get("originCover")
                                   or video.get("origin_cover") or video.get("dynamicCover"))
            cand = {"url": _https(url), "title": desc, "nickname": nickname or "",
                    "cover": _https(cover), "images": []}
            if str(node.get("id") or node.get("awemeId") or node.get("aweme_id") or "") == str(resource_id):
                return cand
            best = best or cand
    return best


def _tiktok_video_url(video: dict) -> str:
    """优先无水印 playAddr，回退 downloadAddr / bitrateInfo[].PlayAddr.UrlList。"""
    for key in ("playAddr", "play_addr", "downloadAddr", "download_addr"):
        u = _url_from_list(video.get(key))
        if u:
            return u
    bitrate = video.get("bitrateInfo") or video.get("bitrate_info")
    if isinstance(bitrate, list):
        for it in bitrate:
            u = _url_from_list(it)
            if u:
                return u
    return ""
