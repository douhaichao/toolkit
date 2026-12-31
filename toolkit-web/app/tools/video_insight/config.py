"""Fixed video-insight product rules plus shared platform availability checks."""

from app.core import settings_store as store
from app.core.config import settings
from .depth import options

# These are product rules, not operator settings. Change them with code review so
# quotes, Desktop sampling and server execution cannot silently drift apart.
RULES = {
    "official_enabled": True,
    "desktop_cyok_enabled": True,
    "media_preparation_enabled": True,
    "legacy_server_full_enabled": False,
    "max_seconds": 300,
    "ocr_frames": 6,
    "visual_max_frames": 18,
    "worker_concurrency": 2,
    "retention_days": 30,
    "visual_model": "qwen-vl-max",
    "asr_model": "fun-asr",
    "ocr_model": "qwen-vl-ocr",
    "analysis_model": "qwen-plus",
}


def value(key):
    return RULES[key]


def capabilities():
    reason = ""
    if not store.feature_enabled("proxy_enabled"):
        reason = "请管理员在后台「AI 能力」打开「启用代理模式」"
    elif not store.get_str("builtin_dashscope_key", getattr(settings, "builtin_dashscope_key", "")):
        reason = "请管理员在后台「AI 能力」配置「内置百炼 Key」"
    official = not reason
    return {
        "schema_version": 2,
        "cloud_insight_enabled": bool(official),
        "selectable_outputs_enabled": True,
        "cloud_outputs": ["transcript", "prompt", "storyboard"],
        "desktop_outputs": ["transcript", "prompt", "storyboard", "ocr", "creative_plan"],
        "analysis_depths": options(),
        "enabled": bool(official),
        "official_enabled": bool(official),
        "official_reason": reason,
        "reason": reason,
        "desktop_cyok_enabled": True,
        "media_preparation_enabled": True,
        "desktop_artifacts_enabled": bool(official),
        "legacy_server_full_enabled": False,
        "minimum_desktop_version": "1.4.4",
        "platforms": [
            "douyin",
            "xhs",
            "bilibili",
            "kuaishou",
            "tiktok",
            "video-download",
        ],
        "max_seconds": value("max_seconds"),
        "max_bytes": settings.media_max_mb * 1024 * 1024,
        "retention_days": value("retention_days"),
        "visual_max_frames": value("visual_max_frames"),
        "ocr_frames": value("ocr_frames"),
    }
