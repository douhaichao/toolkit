"""Extract one supported public platform URL without performing network requests."""
import re
from html import unescape
from urllib.parse import urlsplit

HOSTS = {
    "douyin": ("douyin.com", "iesdouyin.com"),
    "xhs": ("xiaohongshu.com", "xhslink.com"),
    "bilibili": ("bilibili.com", "b23.tv"),
    "kuaishou": ("kuaishou.com", "gifshow.com"),
    "tiktok": ("tiktok.com",),
    "video-download": ("weixin.qq.com",),
}


def normalize_share_link(text):
    candidates = list(dict.fromkeys(
        unescape(url).rstrip('.,;!?:')
        for url in re.findall(r'https?://[^\s<>\[\](){}"\'，。！？；、【】（）“”‘’]+', text, re.I)
    ))
    if not candidates:
        raise ValueError("未找到视频网址，请粘贴包含 http/https 链接的完整分享文案")
    if len(candidates) != 1:
        raise ValueError("检测到多个不同链接，请每次只提交一个视频")
    url = candidates[0]
    try:
        parsed = urlsplit(url)
        valid = (len(url) <= 2048 and not parsed.username and not parsed.password
                 and parsed.port in (None, 80, 443) and '\\' not in url)
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("无效的平台链接")
    for platform, hosts in HOSTS.items():
        if any(parsed.hostname == h or (parsed.hostname or '').endswith('.' + h) for h in hosts):
            return url, platform
    raise ValueError("暂不支持该链接，请使用抖音、小红书、B站、快手、TikTok 或受支持的视频号链接")
