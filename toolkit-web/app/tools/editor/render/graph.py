"""EDL → 渲染图：解析、按轨道边界切段、算出每段该画什么。

为什么要切段（design §4）：一条 filter_complex 把几十个片段全接起来，复杂度随轨道数
指数上升，且改一个片段就得全片重渲。切成段之后，用户改第 3 段只有第 3 段重渲，
其余命中缓存 —— 这既省钱，也让「改一个字重新导出」变得可接受。

切点 = 任一视频/贴纸轨的片段边界（字幕与音频是全局叠加，不参与切段：
字幕改一句不该让画面重渲）。
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional

from app.tools.editor.edl import EPS, Clip, Edl

# 切段用的轨道类型：只有画面类参与（音频/字幕全局叠加）
_VISUAL_TYPES = ("video", "sticker")

# 段数硬上限：一段 = 一条 ffmpeg 命令，超过这个量级的「成片」不可能是正常创作，
# 只会是构造出来打满 CPU 的输入。
MAX_SEGMENTS = 2000


class GraphError(ValueError):
    """渲染图构建失败（消息面向使用者）。"""


@dataclass
class Layer:
    """段内的一个可见图层（某个片段在本段的局部取材）。"""
    clip: Clip
    track_id: str
    track_type: str
    z: int
    # 该段内要用的素材区间（已换算回素材内部时间，含变速）
    src_in: float
    src_out: float

    @property
    def asset_id(self) -> Optional[int]:
        return self.clip.assetId


@dataclass
class Segment:
    """时间轴上的一段。段内图层集合固定，可独立渲染成一个中间文件。"""
    index: int
    start: float
    end: float
    layers: list[Layer] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return round(self.end - self.start, 6)

    def hash_key(self, canvas: dict, asset_versions: Optional[dict] = None,
                 still_assets: Optional[set] = None) -> str:
        """段哈希：段内所有图层参数 + 画布 + 素材版本。

        素材被替换（同 id 换了文件）时 asset_versions 变化 → 哈希失效 → 重渲，
        这是缓存正确性的关键：只按 clip 参数算哈希会漏掉「素材换了但参数没变」。
        """
        payload = {
            "canvas": canvas,
            "dur": round(self.duration, 3),
            "layers": [{
                "asset": lay.asset_id,
                "ver": (asset_versions or {}).get(lay.asset_id, ""),
                "z": lay.z,
                "type": lay.track_type,
                "src": [round(lay.src_in, 4), round(lay.src_out, 4)],
                "speed": lay.clip.speed,
                "transform": lay.clip.transform.model_dump(),
                "filters": [f.model_dump() for f in lay.clip.filters],
                "volume": lay.clip.volume,
                # 贴纸动效与「是否静态图」都改变成片画面，改了必须重渲（tasks 9.3）
                "fade": [lay.clip.fadeIn, lay.clip.fadeOut],
                "motion": lay.clip.motion.model_dump() if lay.clip.motion else None,
                "still": lay.asset_id in (still_assets or ()),
            } for lay in sorted(self.layers, key=lambda x: (x.z, x.clip.id))],
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


@dataclass
class RenderGraph:
    edl: Edl
    segments: list[Segment]
    duration: float

    @property
    def audio_clips(self) -> list[tuple[Clip, str]]:
        """全局音频片段（不参与切段，最后统一混流）。"""
        out = []
        for t in self.edl.tracks:
            if t.type == "audio":
                out.extend((c, t.id) for c in t.clips)
        return out

    @property
    def subtitle_tracks(self) -> list:
        return [t for t in self.edl.tracks if t.type == "subtitle" and t.cues]

    def asset_ids(self) -> list[int]:
        return self.edl.asset_ids()


def _cut_points(edl: Edl, total: float) -> list[float]:
    """切点集合 = 0、总时长、以及每个画面片段的起止点。"""
    pts = {0.0, round(total, 6)}
    for t in edl.tracks:
        if t.type not in _VISUAL_TYPES:
            continue
        for c in t.clips:
            pts.add(round(c.start, 6))
            pts.add(round(min(c.timeline_end, total), 6))
    return sorted(p for p in pts if -EPS <= p <= total + EPS)


def _layer_for(c: Clip, track_id: str, track_type: str, z: int,
               seg_start: float, seg_end: float) -> Optional[Layer]:
    """片段 c 在 [seg_start, seg_end) 内的局部取材；不相交返回 None。

    时间轴 → 素材内部时间的换算必须带上 speed：时间轴走 1 秒，素材走 speed 秒。
    """
    if c.timeline_end <= seg_start + EPS or c.start >= seg_end - EPS:
        return None
    off_start = max(0.0, seg_start - c.start)          # 相对片段起点的时间轴偏移
    off_end = min(c.timeline_duration, seg_end - c.start)
    return Layer(
        clip=c, track_id=track_id, track_type=track_type, z=z,
        src_in=round(c.in_ + off_start * c.speed, 6),
        src_out=round(c.in_ + off_end * c.speed, 6),
    )


def build(edl: Edl) -> RenderGraph:
    """EDL → 渲染图。EDL 已在 edl.parse 阶段校验过，这里只做结构转换。

    用**扫描线**而不是「每段遍历所有片段」：后者是 O(段 × 片段)，片段数一多就爆
    （实测 6000 片段要 10.6 秒，35000 片段要几小时）。这里每条轨道各持一个游标，
    随段推进只前进不回头，整体退化到 O(片段 + 段 × 当前重叠数)。
    """
    total = edl.computed_duration()
    if total <= 0:
        return RenderGraph(edl=edl, segments=[], duration=0.0)

    visual_tracks = [t for t in edl.tracks if t.type in _VISUAL_TYPES]
    # 每条轨道的片段按起点排序，配一个游标；active 保存「当前段可能相交」的片段
    ordered = [(t, sorted(t.clips, key=lambda c: c.start)) for t in visual_tracks]
    cursors = [0] * len(ordered)
    active: list[list] = [[] for _ in ordered]

    pts = _cut_points(edl, total)
    if len(pts) - 1 > MAX_SEGMENTS:
        raise GraphError(
            f"时间轴切出的片段过多（{len(pts) - 1} 段，上限 {MAX_SEGMENTS}）——"
            "多半是存在大量极短片段，请合并后再导出")

    segments: list[Segment] = []
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        if b - a <= EPS:            # 同一时刻的重复切点（多轨对齐时常见）
            continue
        seg = Segment(index=len(segments), start=a, end=b)
        for ti, (t, clips) in enumerate(ordered):
            # 把起点已进入本段的片段收进 active
            while cursors[ti] < len(clips) and clips[cursors[ti]].start < b - EPS:
                active[ti].append(clips[cursors[ti]])
                cursors[ti] += 1
            # 已经整体结束的片段移出 active（只做一次线性清理，摊还 O(1)）
            if active[ti]:
                active[ti] = [c for c in active[ti] if c.timeline_end > a + EPS]
            for c in active[ti]:
                lay = _layer_for(c, t.id, t.type, t.z, a, b)
                if lay is not None:
                    seg.layers.append(lay)
        seg.layers.sort(key=lambda x: x.z)
        segments.append(seg)
    return RenderGraph(edl=edl, segments=segments, duration=total)
