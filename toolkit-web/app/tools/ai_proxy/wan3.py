"""Wan 3.0 Beijing contract: validated requests and frozen billing context.

Official references (verified 2026-09-18):
https://help.aliyun.com/zh/model-studio/wan3-video-generation-api-reference
https://help.aliyun.com/zh/model-studio/model-pricing
Input video AND output video seconds are billable; reference audio is not.
"""
from __future__ import annotations

import ipaddress
import json
import math
import re
from urllib.parse import urlsplit

from app.core import settings_store as store

MODEL = "wan3.0-video"
RESOLUTIONS = ("480P", "720P", "1080P")
RATIOS = ("adaptive", "21:9", "16:9", "4:3", "1:1", "3:4", "9:16")
MEDIA_LIMITS = {"reference_image": 10, "reference_video": 5, "reference_audio": 5,
                "first_frame": 1, "last_frame": 1}
SNAPSHOT_PREFIX = "wan3:"


def price_key(resolution: str) -> str:
    return f"{MODEL}-{resolution}"


def clean_parameters(raw: dict | None) -> dict:
    raw = raw or {}
    resolution = raw.get("resolution", "720P")
    ratio = raw.get("ratio", "9:16")
    duration = raw.get("duration", 5)
    if resolution not in RESOLUTIONS:
        raise ValueError("Wan 3.0 分辨率须为 480P、720P 或 1080P")
    if ratio not in RATIOS:
        raise ValueError("Wan 3.0 不支持该画面比例")
    if type(duration) is not int or (duration != -1 and not 2 <= duration <= 30):
        raise ValueError("Wan 3.0 时长须为 -1（智能时长）或 2～30 秒整数")
    params = {"resolution": resolution, "duration": duration, "ratio": ratio}
    for key, default in (("audio", True), ("prompt_extend", False)):
        value = raw.get(key, default)
        if type(value) is not bool:
            raise ValueError(f"{key} 须为布尔值")
        params[key] = value
    return params


def _media_url(value) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 4096:
        raise ValueError("参考素材缺少有效的公网地址")
    url = value.strip()
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("https", "http") or not parts.hostname or parts.username or parts.password or parts.port not in (None, 80, 443):
            raise ValueError()
        if parts.hostname.lower() == "localhost":
            raise ValueError()
        try:
            address = ipaddress.ip_address(parts.hostname)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise ValueError()
    except ValueError:
        raise ValueError("参考素材必须是 HTTP(S) 公网地址") from None
    return url


def build_payload(raw_input: dict, raw_parameters: dict) -> tuple[dict, dict]:
    prompt = raw_input.get("prompt", "")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 5000:
        raise ValueError("请填写 1～5000 字的视频提示词")
    raw_media = raw_input.get("media", [])
    if not isinstance(raw_media, list) or len(raw_media) > 20:
        raise ValueError("参考素材须为列表且最多 20 个")
    media, counts = [], {}
    for item in raw_media:
        if not isinstance(item, dict) or not isinstance(item.get("type"), str) or item["type"] not in MEDIA_LIMITS:
            raise ValueError("不支持该参考素材类型")
        kind = item["type"]
        counts[kind] = counts.get(kind, 0) + 1
        if counts[kind] > MEDIA_LIMITS[kind]:
            raise ValueError(f"{kind} 素材数量超出上限")
        media.append({"type": kind, "url": _media_url(item.get("url"))})
    if any(k in counts for k in ("first_frame", "last_frame")) and any(k.startswith("reference_") for k in counts):
        raise ValueError("首尾帧不能与参考图片、视频或音频混用")
    if "last_frame" in counts and "first_frame" not in counts:
        raise ValueError("尾帧需要同时提供首帧")
    inp = {"prompt": prompt.strip()}
    if media:
        inp["media"] = media
    return inp, clean_parameters(raw_parameters)


def has_video(inp: dict) -> bool:
    return any(m.get("type") == "reference_video" for m in inp.get("media", []))


def hold_seconds(params: dict, *, has_video: bool = False) -> int:
    # Never trust a client-supplied input duration. Valid input+output <= 30s.
    duration = clean_parameters(params)["duration"]
    if duration == -1:
        return 30  # Smart duration is chosen by the provider; input+output share this ceiling.
    return min(30, duration + 15) if has_video else duration


def endpoint(workspace: str | None = None) -> str:
    current_configuration = workspace is None
    if current_configuration:
        workspace = store.get_str("wan3_workspace_id", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", workspace or ""):
        raise ValueError("Wan 3.0 北京业务空间尚未部署，请联系运维核对服务端配置和内置百炼 Key 权限")
    expected_host = f"{workspace}.cn-beijing.maas.aliyuncs.com"
    host = expected_host
    # Old task snapshots pass their frozen workspace explicitly. Do not let a
    # later deployment's Host redirect polling for already-submitted tasks.
    if current_configuration:
        configured_host = store.get_str("wan3_api_host", "").strip()
        if configured_host and configured_host != expected_host:
            raise ValueError("Wan 3.0 API Host 与北京业务空间 ID 不一致，请联系运维检查部署配置")
        host = configured_host or expected_host
    return f"https://{host}/api/v1"


def snapshot(params: dict, *, has_video: bool, note: str = "") -> str:
    from . import pricing
    params = clean_parameters(params)
    base = endpoint()
    workspace = base.split("//", 1)[1].split(".", 1)[0]
    price = pricing.model_price(price_key(params["resolution"]))
    if not price:
        raise ValueError("Wan 3.0 价目表缺失")
    data = {"w": workspace, "p": price["price"], "r": params["resolution"],
            "d": params["duration"], "v": bool(has_video), "n": (note or "")[:30]}
    # wallet.pre_consume has a 200-character note limit. Compact JSON is durable
    # across process restarts and needs no schema migration.
    result = SNAPSHOT_PREFIX + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(result) > 200:
        data["n"] = ""
        result = SNAPSHOT_PREFIX + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return result


def _snapshot(note: str) -> dict:
    if not note.startswith(SNAPSHOT_PREFIX):
        raise ValueError("Wan 3.0 计费快照缺失，不能自动结算")
    return json.loads(note[len(SNAPSHOT_PREFIX):])


def task_base(txn) -> str:
    return endpoint(_snapshot(txn.note)["w"])


def snapshot_amount(note: str) -> float:
    from .pricing import yuan_ceil
    data = _snapshot(note)
    return yuan_ceil(data["p"] * hold_seconds({"duration": data["d"]}, has_video=data["v"]))


def display_note(note: str) -> str:
    try:
        return _snapshot(note).get("n", "")
    except (ValueError, TypeError, KeyError):
        return note


def final_cost(txn, usage: dict) -> float | None:
    from .pricing import yuan_ceil
    data = _snapshot(txn.note)
    output = usage.get("output_video_duration")
    input_seconds = usage.get("input_video_duration", 0 if not data["v"] else None)
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0 for v in (output, input_seconds)) or output <= 0:
        return None  # Keep the hold pending for reconciliation; don't guess actual usage.
    return min(txn.amount, yuan_ceil((output + input_seconds) * data["p"]))
