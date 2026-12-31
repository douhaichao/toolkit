"""分镜表生成（用户买单）。上限：≤12 镜、≤60 秒（spec: style-imitate）。"""
from __future__ import annotations

from app.tools.ad_studio import prompts
from app.tools.ad_studio.services.ai_client import AiError, parse_json, user_chat

__all__ = ["AiError", "gen_storyboard", "MAX_SHOTS", "MAX_SECONDS"]

MAX_SHOTS = 12
MAX_SECONDS = 60


def gen_storyboard(session, user, voiceover: str, dna: dict | None,
                   target_seconds: int | None = None) -> tuple[list, float]:
    """口播脚本 + DNA → 分镜数组。

    target_seconds（用户选的 15/30 秒）会传进 prompt 收口总时长 —— 不给的话模型会按
    avg_shot_time 铺满镜数，总时长与用户所选对不上。超限仍由下面的裁剪兜底。
    """
    if target_seconds:
        target_seconds = max(5, min(int(target_seconds), MAX_SECONDS))
    res = user_chat(session, user,
                    prompts.storyboard_system(MAX_SHOTS, MAX_SECONDS, target_seconds),
                    prompts.storyboard_user(voiceover, dna, target_seconds),
                    temperature=0.6, title="广告工坊 · 分镜生成")
    shots = parse_json(res.get("content", ""))
    if not isinstance(shots, list) or not shots:
        raise AiError("分镜生成结果为空，请重试")
    cleaned, total = [], 0.0
    for i, s in enumerate(shots[:MAX_SHOTS], start=1):
        if not isinstance(s, dict):
            continue
        try:
            seconds = max(1.0, round(float(s.get("seconds") or 2), 1))
        except (TypeError, ValueError):
            seconds = 2.0
        if total + seconds > MAX_SECONDS:
            break
        total += seconds
        cleaned.append({"seq": i, "seconds": seconds,
                        "visual": str(s.get("visual") or "").strip(),
                        "subtitle": str(s.get("subtitle") or "").strip(),
                        "shot_type": str(s.get("shot_type") or "中景").strip()})
    if not cleaned:
        raise AiError("分镜生成结果不可用，请重试")
    cleaned = _fit_duration(cleaned, target_seconds)
    return cleaned, float(res.get("cost") or 0)


def _fit_duration(shots: list, target_seconds: int | None) -> list:
    """总时长偏离目标超 10% 时等比缩放每镜时长。

    光靠 prompt 约束不住（实测 30 秒目标出 38.4 秒、加约束后仍 33.8 秒），而分镜时长本质
    只是配音时长的分配比例，等比缩放不动画面内容与字幕，是确定性的收口手段。
    每镜仍保底 1 秒（t2v 生不出更短的片段），因此缩放后允许略高于目标。
    """
    if not target_seconds or not shots:
        return shots
    total = sum(s["seconds"] for s in shots)
    if total <= 0 or abs(total - target_seconds) / target_seconds <= 0.10:
        return shots
    ratio = target_seconds / total
    for s in shots:
        s["seconds"] = max(1.0, round(s["seconds"] * ratio, 1))
    return shots
