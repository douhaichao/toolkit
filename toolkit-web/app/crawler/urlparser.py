"""URLParser：统一解析分享链接（设计方案 §3.3）。

分享文案 → 提取链接 → 跟随 302 → 真实链接 → 平台 + resource_id。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 "
       "(KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1")

_URL_RE = re.compile(r"https?://[^\s\"'，,）)]+", re.I)

# 平台域名特征
_PLATFORM_HOSTS = {
    "douyin": ("douyin.com", "iesdouyin.com", "v.douyin.com"),
    "xhs": ("xiaohongshu.com", "xhslink."),  # 短链 .com/.cn 两套域名，只匹配到点号
    "bilibili": ("bilibili.com", "b23.tv"),
    "kuaishou": ("kuaishou.com", "chenzhongtech.com"),
    "tiktok": ("tiktok.com", "vm.tiktok.com", "vt.tiktok.com"),
}

# resource_id 提取
_DOUYIN_ID_RE = re.compile(r"/(?:video|note|share/(?:video|note|slides))/(\d+)")
_XHS_ID_RE = re.compile(r"/(?:explore|discovery/item|item)/([0-9a-fA-F]{16,})")
_BILI_BV_RE = re.compile(r"(BV[0-9A-Za-z]{10})")            # BV 号大小写敏感，不加 re.I
_BILI_AV_RE = re.compile(r"/video/av(\d+)", re.I)
# 快手真实作品页 id（短链 /f/{code}、v.kuaishou.com/{code} 不在此，交给 302 跟随）
_KS_ID_RE = re.compile(r"/(?:short-video|photo)/([0-9a-zA-Z_-]+)")
# TikTok 作品页 id（短链 vm/vt.tiktok.com/{code} 不在此，交给 302 跟随）
_TIKTOK_ID_RE = re.compile(r"/(?:video|photo|v)/(\d+)")


@dataclass
class PlatformInfo:
    platform: str
    real_url: str
    resource_id: str


def _pick_url(text: str) -> str:
    m = _URL_RE.search(text or "")
    return m.group(0) if m else (text or "").strip()


def _detect_platform(url: str) -> str:
    low = url.lower()
    for plat, hosts in _PLATFORM_HOSTS.items():
        if any(h in low for h in hosts):
            return plat
    return ""


def _extract_id(platform: str, url: str) -> str:
    if platform == "douyin":
        m = _DOUYIN_ID_RE.search(url)
        return m.group(1) if m else ""
    if platform == "xhs":
        m = _XHS_ID_RE.search(url)
        return m.group(1) if m else ""
    if platform == "bilibili":
        m = _BILI_BV_RE.search(url)
        if m:
            return m.group(1)
        m2 = _BILI_AV_RE.search(url)
        return ("av" + m2.group(1)) if m2 else ""
    if platform == "kuaishou":
        m = _KS_ID_RE.search(url)
        return m.group(1) if m else ""
    if platform == "tiktok":
        m = _TIKTOK_ID_RE.search(url)
        return m.group(1) if m else ""
    return ""


async def parse(share_text: str) -> PlatformInfo:
    """解析分享文案 → PlatformInfo。短链先跟随重定向拿真实地址。"""
    raw = _pick_url(share_text)
    platform = _detect_platform(raw)
    real_url = raw
    # 短链 / 未直接带 id：跟随重定向
    if not _extract_id(platform, raw) or "v.douyin.com" in raw or "xhslink." in raw:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True, trust_env=False) as c:
            try:
                resp = await c.get(raw, headers={"User-Agent": _UA})
                real_url = str(resp.url)
            except Exception:  # noqa: BLE001
                real_url = raw
        if not platform:
            platform = _detect_platform(real_url)
    resource_id = _extract_id(platform, real_url) or _extract_id(platform, raw)
    return PlatformInfo(platform=platform, real_url=real_url, resource_id=resource_id)
