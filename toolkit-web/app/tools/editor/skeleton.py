"""从分镜初始化 EDL 骨架（design §6）。

用户进编辑器时不该面对一条空白时间轴。拿广告工坊（或任何脚本）的分镜，按每镜时长
在时间轴上切好位，生成：

  · 视频轨：每镜一个**空占位片段**（`assetId=None`），带该镜的 `visual` 建议 —— 用户只需
    往槽位里填素材；
  · 字幕轨：每镜一条 cue，时间轴与视频槽位对齐；
  · 音频轨：有配音就铺一条，没有则留空。

占位片段的 `in/out` 用镜头时长本身（素材填进来后由前端按真实时长纠正），
这样时间轴长度从一开始就是对的，字幕不会错位。
"""
from __future__ import annotations

from typing import Any, Optional

from app.tools.editor.edl import EDL_VERSION, Edl, parse

# 竖屏短视频默认画布（抖音/视频号主流规格）
DEFAULT_CANVAS = {"w": 1080, "h": 1920, "fps": 30, "bg": "#000"}
MIN_SHOT_SECONDS = 0.5


class SkeletonError(ValueError):
    """分镜数据不足以建骨架（消息面向用户）。"""


def _shot_seconds(shot: dict) -> float:
    try:
        v = float(shot.get("seconds") or 0)
    except (TypeError, ValueError):
        v = 0.0
    return max(v, MIN_SHOT_SECONDS)


def from_storyboard(storyboard: list[dict], *,
                    canvas: Optional[dict] = None,
                    audio_asset_id: Optional[int] = None,
                    audio_duration: Optional[float] = None,
                    meta: Optional[dict[str, Any]] = None) -> Edl:
    """分镜数组 → EDL 骨架。

    storyboard 每项形如 {seq, seconds, visual, subtitle, shot_type}
    （即 ad_studio 的分镜结构，也是脚本文档的通用结构）。
    """
    shots = [s for s in (storyboard or []) if isinstance(s, dict)]
    if not shots:
        raise SkeletonError("这条脚本还没有分镜，请先生成分镜再进编辑器")

    video_clips: list[dict] = []
    cues: list[dict] = []
    t = 0.0
    for i, shot in enumerate(shots, start=1):
        dur = _shot_seconds(shot)
        video_clips.append({
            "id": f"v{i}",
            "assetId": None,                 # 空占位槽，等用户填素材
            "in": 0.0, "out": round(dur, 3),
            "start": round(t, 3),
            "hint": str(shot.get("visual") or "").strip()[:500],
        })
        text = str(shot.get("subtitle") or "").strip()
        if text:
            cues.append({"start": round(t, 3), "end": round(t + dur, 3), "text": text})
        t += dur

    tracks: list[dict] = [{"id": "v1", "type": "video", "z": 0, "clips": video_clips}]
    if audio_asset_id:
        # 配音通常与分镜总长不完全相等：以配音真实时长为准，避免尾部被 -shortest 截掉
        dur = float(audio_duration or t)
        tracks.append({"id": "a1", "type": "audio", "clips": [{
            "id": "a1c1", "assetId": audio_asset_id,
            "in": 0.0, "out": round(max(dur, MIN_SHOT_SECONDS), 3), "start": 0.0,
            "volume": 1.0, "fadeOut": 0.3,
        }]})
    if cues:
        tracks.append({"id": "s1", "type": "subtitle", "cues": cues})

    return parse({
        "version": EDL_VERSION,
        "canvas": canvas or DEFAULT_CANVAS,
        "tracks": tracks,
        "meta": meta or {},
    })


def from_ad_project(project) -> Edl:
    """广告工坊工程 → EDL 骨架（design §7 收编 ad_studio 成片的入口）。

    project 是 `ad_studio.models.AdProject`；这里只读它的分镜与配音，不反向依赖 ad_studio 的逻辑。
    """
    sb = project.storyboard_json if isinstance(project.storyboard_json, list) else []
    if not sb:
        raise SkeletonError("该广告工程还没有分镜，请先在工坊里生成分镜")
    return from_storyboard(
        sb,
        meta={"source": "ad_studio", "adProjectId": project.id, "aigc": True,
              "templateId": project.template_id},
    )
