"""EDL（Edit Decision List）契约 —— 时间轴的唯一表示法，三端共用。

设计出处：openspec/changes/add-edit-project-edl/design.md §1。几条硬约定写在校验器里，
不靠文档口口相传：

  · 时间单位一律**秒（float）**，不用帧号 —— fps 可变，帧号不跨设备；
  · `in`/`out` 是素材内部取材区间，`start` 是时间轴落点，片段时长 = `(out-in)/speed`；
  · `transform.x/y` 归一化 0~1（相对画布，左上为原点），`scale` 相对「铺满画布」；
  · 同类型轨道的 `z` 不可重复；
  · **未知字段绝不静默忽略** —— 高版本 EDL、未知滤镜/转场一律报错。静默跳过会渲染出
    用户没预期的片子，比直接失败更糟。

首版（EDL_VERSION=1）只支持 fade 转场 + lut 滤镜，其余在校验期明确拒绝（design §3.8）。
"""
from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

EDL_VERSION = 1                  # 当前支持的最高版本；高于它一律报错
SUPPORTED_FILTERS = {"lut"}      # 首版支持的滤镜 type
SUPPORTED_TRANSITIONS = {"fade"}  # 首版支持的转场 type
# 贴纸运动（add-dh-insert-compose 原位补充）。push_in 暂不开放：缩放动画在生产的
# ffmpeg 4.4 上没有可靠的逐帧缩放手段（scale 的时间变量版本不确定、zoompan 要求已知尺寸），
# 没在 4.4 上验证过就不进白名单——未知类型一律报错，不静默跳过。
SUPPORTED_MOTIONS = {"none", "slide_down"}
TRACK_TYPES = ("video", "audio", "subtitle", "sticker")

EPS = 1e-6                       # 浮点比较容差：秒级时间轴上 1 微秒以内视为相等


class EdlError(ValueError):
    """EDL 不合法。message 直接面向使用者，说清哪一条约定被违反。"""


# ---------------------------------------------------------------- 基本结构

class Canvas(BaseModel):
    w: int = Field(1080, gt=0, le=7680)
    h: int = Field(1920, gt=0, le=7680)
    fps: int = Field(30, gt=0, le=120)
    bg: str = "#000"


class Transform(BaseModel):
    """归一化坐标系：x/y ∈ [0,1] 相对画布，(0,0) 为左上；scale 相对「铺满画布」。"""
    x: float = 0.0
    y: float = 0.0
    scale: float = Field(1.0, gt=0)
    rotate: float = 0.0

    @field_validator("x", "y")
    @classmethod
    def _in_unit_range(cls, v: float) -> float:
        # 允许略微出界（做移出画面的动效），但不接受离谱值——多半是误把像素填进来了
        if not (-1.0 <= v <= 2.0):
            raise ValueError(f"transform 坐标须为 0~1 归一化值（当前 {v}），不要填像素")
        return v


class Filter(BaseModel):
    type: str
    name: str = ""
    intensity: float = Field(1.0, ge=0, le=1)

    @field_validator("type")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in SUPPORTED_FILTERS:
            raise ValueError(
                f"不支持的滤镜类型 {v!r}（当前支持 {sorted(SUPPORTED_FILTERS)}）。"
                "渲染器不会静默跳过未知滤镜——那会渲出你没预期的片子。")
        return v


class Transition(BaseModel):
    type: str
    dur: float = Field(0.3, gt=0, le=5)

    @field_validator("type")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in SUPPORTED_TRANSITIONS:
            raise ValueError(
                f"不支持的转场类型 {v!r}（当前支持 {sorted(SUPPORTED_TRANSITIONS)}）")
        return v


class Motion(BaseModel):
    """贴纸的入场运动。slide_down = 自目标位置上方滑入，dur 秒内到位。"""
    type: str = "none"
    dur: float = Field(0.35, gt=0, le=10)


class Clip(BaseModel):
    """一个片段。assetId 为 None 表示占位槽（从脚本初始化的骨架里用，等用户填素材）。"""
    id: str
    assetId: Optional[int] = None
    in_: float = Field(0.0, ge=0, alias="in")
    out: float = Field(..., gt=0)
    start: float = Field(0.0, ge=0)
    speed: float = Field(1.0, gt=0, le=10)
    volume: float = Field(1.0, ge=0, le=4)
    fadeIn: float = Field(0.0, ge=0)
    fadeOut: float = Field(0.0, ge=0)
    denoise: bool = False
    transform: Transform = Field(default_factory=Transform)
    filters: list[Filter] = Field(default_factory=list)
    transitionIn: Optional[Transition] = None
    transitionOut: Optional[Transition] = None
    # 贴纸专用：入场运动。缺省 None = 不动；贴纸的 fadeIn/fadeOut 作用于不透明度
    motion: Optional[Motion] = None
    # 骨架占位用：该镜的画面建议（给用户看的提示，不参与渲染）
    hint: str = ""

    model_config = {"populate_by_name": True}

    @model_validator(mode="after")
    def _check_range(self) -> "Clip":
        if self.out <= self.in_ + EPS:
            raise ValueError(f"片段 {self.id}：out({self.out}) 必须大于 in({self.in_})")
        if self.motion and self.motion.type not in SUPPORTED_MOTIONS:
            raise ValueError(
                f"片段 {self.id}：不支持的运动类型 {self.motion.type!r}"
                f"（当前支持 {sorted(SUPPORTED_MOTIONS)}）。渲染器不会静默跳过未知运动")
        return self

    @property
    def source_duration(self) -> float:
        """素材内部取材长度（未变速）。"""
        return self.out - self.in_

    @property
    def timeline_duration(self) -> float:
        """在时间轴上占用的时长 = (out-in)/speed —— 变速片段的长度由此决定。"""
        return self.source_duration / self.speed

    @property
    def timeline_end(self) -> float:
        return self.start + self.timeline_duration


class SubtitleStyle(BaseModel):
    # 默认字体必须与部署镜像里实际装了的 CJK 字体族名一致（Dockerfile 装 fonts-noto-cjk），
    # 否则 libass 找不到字体、中文会渲成方框。
    font: str = "Noto Sans CJK SC"
    size: int = Field(56, gt=0, le=400)
    color: str = "#fff"
    stroke: str = "#000"
    strokeWidth: int = Field(3, ge=0, le=20)
    align: Literal["top", "center", "bottom"] = "bottom"
    marginV: int = Field(180, ge=0)


class Cue(BaseModel):
    start: float = Field(..., ge=0)
    end: float = Field(..., gt=0)
    text: str
    emphasis: bool = False

    @model_validator(mode="after")
    def _check_range(self) -> "Cue":
        if self.end <= self.start + EPS:
            raise ValueError(f"字幕「{self.text[:12]}」：end 必须大于 start")
        return self


# 规模上限：切段是 O(段 × 片段)，不设上限的话一份 2MB 的 EDL 能塞进几万个片段，
# 让 build() 跑几小时 CPU —— 而 /ffmpeg-plan 是不计费的接口，等于一个免费的 DoS 入口。
# 这些数字对真实创作绰绰有余（一条 30 分钟片按 2 秒一镜也才 900 个片段）。
MAX_CLIPS_PER_TRACK = 2000
MAX_CUES_PER_TRACK = 5000
MAX_TRACKS = 64
MAX_TOTAL_CLIPS = 4000


class Track(BaseModel):
    id: str
    type: Literal["video", "audio", "subtitle", "sticker"]
    z: int = 0
    clips: list[Clip] = Field(default_factory=list, max_length=MAX_CLIPS_PER_TRACK)
    style: Optional[SubtitleStyle] = None
    cues: list[Cue] = Field(default_factory=list, max_length=MAX_CUES_PER_TRACK)

    @model_validator(mode="after")
    def _check_shape(self) -> "Track":
        if self.type == "subtitle":
            if self.clips:
                raise ValueError(f"字幕轨 {self.id} 用 cues 承载内容，不该有 clips")
        elif self.cues:
            raise ValueError(f"{self.type} 轨 {self.id} 不该有 cues（那是字幕轨专用）")
        return self


class Edl(BaseModel):
    version: int = EDL_VERSION
    canvas: Canvas = Field(default_factory=Canvas)
    duration: float = Field(0.0, ge=0)
    tracks: list[Track] = Field(default_factory=list, max_length=MAX_TRACKS)
    meta: dict[str, Any] = Field(default_factory=dict)

    @field_validator("version")
    @classmethod
    def _version_supported(cls, v: int) -> int:
        if v > EDL_VERSION:
            raise ValueError(
                f"该工程由更新版本创建（EDL v{v}，当前支持 v{EDL_VERSION}），请更新客户端后再打开。")
        if v < 1:
            raise ValueError(f"非法的 EDL 版本号：{v}")
        return v

    @model_validator(mode="after")
    def _check_tracks(self) -> "Edl":
        total_clips = sum(len(t.clips) for t in self.tracks)
        if total_clips > MAX_TOTAL_CLIPS:
            raise ValueError(
                f"时间轴片段过多（{total_clips} 个，上限 {MAX_TOTAL_CLIPS}）——"
                "请拆分成多个工程分别导出")
        seen_ids: set[str] = set()
        z_by_type: dict[str, set[int]] = {}
        for t in self.tracks:
            if t.id in seen_ids:
                raise ValueError(f"轨道 id 重复：{t.id}")
            seen_ids.add(t.id)
            zs = z_by_type.setdefault(t.type, set())
            if t.z in zs:
                raise ValueError(f"同类型轨道的 z 不可重复：{t.type} 轨已有 z={t.z}")
            zs.add(t.z)

            clip_ids: set[str] = set()
            for c in t.clips:
                if c.id in clip_ids:
                    raise ValueError(f"轨道 {t.id} 内片段 id 重复：{c.id}")
                clip_ids.add(c.id)
        return self

    # ---- 派生计算（design §1.4）----

    def computed_duration(self) -> float:
        """成片时长 = 所有轨道内容的最远终点。字幕/贴纸也算，避免尾字幕被截掉。"""
        end = 0.0
        for t in self.tracks:
            for c in t.clips:
                end = max(end, c.timeline_end)
            for q in t.cues:
                end = max(end, q.end)
        return round(end, 3)

    def cover_time(self) -> float:
        """封面帧取样点：首个有素材的视频片段起点后 1 秒（避开转场黑场），无则取 0。"""
        for t in self.tracks:
            if t.type != "video":
                continue
            for c in sorted(t.clips, key=lambda x: x.start):
                if c.assetId is not None:
                    return round(min(c.start + 1.0, max(c.timeline_end - 0.1, c.start)), 3)
        return 0.0

    def asset_ids(self) -> list[int]:
        """EDL 引用到的全部素材 id（去重，保持出现顺序）。"""
        out: list[int] = []
        for t in self.tracks:
            for c in t.clips:
                if c.assetId is not None and c.assetId not in out:
                    out.append(c.assetId)
        return out

    def has_placeholder(self) -> bool:
        """是否还有未填素材的占位槽（骨架刚生成时为 True）。"""
        return any(c.assetId is None for t in self.tracks for c in t.clips)


# ---------------------------------------------------------------- 对外入口

def parse(data: dict | str) -> Edl:
    """解析并校验 EDL。任何不合法之处抛 EdlError（消息面向使用者）。"""
    import json
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError as e:
            raise EdlError(f"EDL 不是合法 JSON：{e}") from e
    if not isinstance(data, dict):
        raise EdlError("EDL 必须是一个 JSON 对象")
    try:
        edl = Edl.model_validate(data)
    except ValidationError as e:
        raise EdlError(_readable(e)) from e
    return edl


def dump(edl: Edl) -> dict:
    """序列化回 JSON 可写形式（`in_` 还原成 `in`）。

    **不用 exclude_none**：`assetId: null` 是有语义的 —— 它表示「这是个等填素材的空槽」。
    把它排除掉，前端就分不清「空槽」和「没有这个字段」，骨架里的占位槽会整个消失。
    """
    return edl.model_dump(by_alias=True)


def dump_json(edl: Edl) -> str:
    """序列化成落库用的 JSON 文本（中文不转义，便于人工排查快照）。"""
    import json
    return json.dumps(dump(edl), ensure_ascii=False, separators=(",", ":"))


def _readable(e: ValidationError) -> str:
    """把 pydantic 的报错压成一两句人话 —— 这些消息会直接显示给用户。"""
    parts = []
    for err in e.errors()[:3]:
        loc = ".".join(str(x) for x in err.get("loc", ()) if x != "__root__")
        msg = err.get("msg", "")
        msg = msg.replace("Value error, ", "")
        parts.append(f"{loc}：{msg}" if loc else msg)
    more = "" if len(e.errors()) <= 3 else f"（另有 {len(e.errors()) - 3} 处问题）"
    return "；".join(parts) + more
