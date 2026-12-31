"""渲染图 → FFmpeg 命令计划（纯数据，可序列化下发）。

**这是全项目唯一一份 ffmpeg 命令生成逻辑。** 云端执行它，桌面端也拉同一份执行 ——
桌面不自己拼参数，否则两端出片长期必然不一致（design §0）。

计划是纯数据，**不含任何提示词、密钥、签名 URL**：素材一律用 `assetId` 引用，
由执行端自己解析成本机路径（桌面）或临时下载路径（云端）。因此计划可以公开下发。

占位符（执行端替换）：
  `{asset:<id>}`      素材文件路径
  `{out:<key>}`       本计划产出的中间/最终文件
  `{file:<key>}`      计划随附的文本辅助文件（concat 列表、字幕），内容在 `artifacts` 里
  `{filterfile:<key>}` 同上，但**用在 -vf/-filter_complex 内部**，执行端必须做滤镜级
                       路径转义（Windows 的 `C:\\` 里冒号会被当参数分隔符、反斜杠会被
                       当转义符，不处理必然报 "Unable to parse option value"）
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Optional

from app.tools.editor.edl import Cue, SubtitleStyle
from app.tools.editor.render.graph import RenderGraph, Segment

PLAN_VERSION = 1

# 输出编码参数：段与成片统一，避免 concat 时因参数不一致被迫重编码
_VCODEC = ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p"]
_ACODEC = ["-c:a", "aac", "-b:a", "192k"]


@dataclass
class PlanInput:
    key: str
    kind: str          # asset
    assetId: Optional[int] = None


@dataclass
class PlanArtifact:
    """执行端需要落盘的文本辅助文件（内容随计划下发，避免执行端再拼一遍）。"""
    key: str
    filename: str
    content: str


@dataclass
class PlanStep:
    id: str
    args: list[str]
    produces: str
    estSeconds: float = 0.0
    cacheKey: str = ""          # 段哈希；命中缓存可跳过该步
    stage: str = ""             # 人话进度（「正在合成第 3 段」）


@dataclass
class CommandPlan:
    planVersion: int
    canvas: dict
    duration: float
    inputs: list[PlanInput] = field(default_factory=list)
    artifacts: list[PlanArtifact] = field(default_factory=list)
    steps: list[PlanStep] = field(default_factory=list)
    output: str = "final"

    def to_dict(self) -> dict[str, Any]:
        return {
            "planVersion": self.planVersion,
            "canvas": self.canvas,
            "duration": self.duration,
            "inputs": [asdict(i) for i in self.inputs],
            "artifacts": [asdict(a) for a in self.artifacts],
            "steps": [asdict(s) for s in self.steps],
            "output": self.output,
        }


# ---------------------------------------------------------------- 片段级参数

def _scale(w: int, h: int) -> str:
    """等比缩放到画布内（不裁切、不拉伸）。"""
    return f"scale={w}:{h}:force_original_aspect_ratio=decrease"


def _pad(w: int, h: int) -> str:
    """补边到画布尺寸，成片尺寸恒定。

    必须排在调色滤镜**之后** —— 否则 colorbalance 会把补出来的黑边一起染色
    （实测暖色滤镜下黑边变成褐色）。用户要调的是画面，不是画布底色。
    """
    return f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1"


def _clip_offset(lay) -> float:
    """本段起点相对片段起点的时间轴偏移（秒）。片段被切点分到多段时，动效要从这里接着算。"""
    return round(max(0.0, (lay.src_in - lay.clip.in_) / lay.clip.speed), 6)


def _sticker_alpha(lay, seg: Segment, still: bool) -> list[str]:
    """贴纸的淡入淡出（作用于不透明度）。

    静态图的输入是从**片段起点**循环出来的（见 _segment_step），所以淡入淡出按片段时间算，
    再 trim 出本段那一截——跨段时第二段接着第一段的透明度走，不会在段边界重置。
    视频贴纸拿不到片段起点之前的帧，只在本段包含片段首尾时做淡入/淡出。
    """
    fi, fo = lay.clip.fadeIn, lay.clip.fadeOut
    clip_dur = lay.clip.timeline_duration
    off = _clip_offset(lay)
    out = []
    if still:
        if fi > 0 or fo > 0:
            out.append("format=rgba")
        if fi > 0:
            out.append(f"fade=t=in:st=0:d={fi}:alpha=1")
        if fo > 0:
            out.append(f"fade=t=out:st={round(max(0.0, clip_dur - fo), 6)}:d={fo}:alpha=1")
        out.append(f"trim=start={off}:duration={seg.duration},setpts=PTS-STARTPTS")
        return out
    starts_here, ends_here = off <= 1e-6, off + seg.duration >= clip_dur - 1e-6
    if (fi > 0 and starts_here) or (fo > 0 and ends_here):
        out.append("format=rgba")
    if fi > 0 and starts_here:
        out.append(f"fade=t=in:st=0:d={fi}:alpha=1")
    if fo > 0 and ends_here:
        out.append(f"fade=t=out:st={round(max(0.0, seg.duration - fo), 6)}:d={fo}:alpha=1")
    return out


# slide_down 的滑入距离（相对画布高）与缓动：先快后慢，到位时速度为 0
SLIDE_DISTANCE = 0.06


def _overlay_y(lay) -> str:
    base = f"(H-h)*{round(lay.clip.transform.y, 4)}"
    m = lay.clip.motion
    if not m or m.type != "slide_down":
        return base
    # overlay 的 t 是本段时间；加上段在片段里的偏移，换成片段时间
    progress = f"min(1,(t+{_clip_offset(lay)})/{m.dur})"
    return f"'{base}-H*{SLIDE_DISTANCE}*pow(1-{progress},2)'"


def _layer_chain(lay, canvas: dict, idx: int, seg: Optional[Segment] = None,
                 still: bool = False) -> tuple[str, str]:
    """单个图层的滤镜链，返回 (filter 片段, 输出标签)。"""
    w, h = canvas["w"], canvas["h"]
    label = f"l{idx}"
    parts = [f"[{idx}:v]"]
    chain = []
    if lay.clip.speed != 1.0:
        chain.append(f"setpts=PTS/{lay.clip.speed}")
    # 贴纸按 transform 缩放到画布比例；视频铺满画布
    is_sticker = lay.track_type == "sticker"
    if is_sticker:
        sw = max(1, int(w * lay.clip.transform.scale))
        chain.append(f"scale={sw}:-1")
        if lay.clip.transform.rotate:
            chain.append(f"rotate={lay.clip.transform.rotate}*PI/180:c=none")
        if seg is not None:
            chain += _sticker_alpha(lay, seg, still)
    else:
        chain.append(_scale(w, h))
    # 调色夹在 scale 与 pad 之间：pad 出来的黑边不该被染色
    for f in lay.clip.filters:
        if f.type == "lut":
            # 首版 lut 用色彩微调近似（真正的 .cube 需随镜像分发，见 tasks 3.8）
            warm = 1.0 + 0.25 * f.intensity if f.name == "warm" else 1.0
            cool = 1.0 - 0.15 * f.intensity if f.name == "cold" else 1.0
            chain.append(f"colorbalance=rs={round(warm - 1, 3)}:bs={round(cool - 1, 3)}")
    if not is_sticker:
        chain.append(_pad(w, h))
    parts.append(",".join(chain) if chain else "null")
    return f"{''.join(parts)}[{label}]", label


def _segment_step(seg: Segment, canvas: dict, cache_key: str,
                  still_assets: Optional[set] = None) -> PlanStep:
    """一段 → 一条 ffmpeg 命令（段内多图层按 z 叠加）。

    still_assets：静态图素材 id。静态图只有一帧，不循环的话 overlay 只是一直重复那一帧，
    淡入和运动都动不起来；所以按画布帧率循环，并从片段起点开始（便于跨段接续动效）。
    """
    w, h, fps = canvas["w"], canvas["h"], canvas["fps"]
    args: list[str] = ["-y"]
    filters: list[str] = []
    labels: list[str] = []

    if not seg.layers:
        # 空段：生成纯色底（不能跳过，否则时间轴会被压缩、字幕全部错位）
        args += ["-f", "lavfi", "-t", f"{seg.duration}",
                 "-i", f"color=c=black:s={w}x{h}:r={fps}"]
        args += ["-t", f"{seg.duration}"] + _VCODEC + ["-an", f"{{out:{seg.index}}}"]
        return PlanStep(id=f"seg{seg.index}", args=args, produces=str(seg.index),
                        estSeconds=seg.duration, cacheKey=cache_key,
                        stage=f"合成第 {seg.index + 1} 段")

    for i, lay in enumerate(seg.layers):
        still = lay.track_type == "sticker" and lay.asset_id in (still_assets or ())
        if still:
            args += ["-loop", "1", "-framerate", str(fps),
                     "-t", f"{round(_clip_offset(lay) + seg.duration, 6)}",
                     "-i", f"{{asset:{lay.asset_id}}}"]
        else:
            src_dur = round(lay.src_out - lay.src_in, 6)
            args += ["-ss", f"{lay.src_in}", "-t", f"{src_dur}",
                     "-i", f"{{asset:{lay.asset_id}}}"]
        chain, label = _layer_chain(lay, canvas, i, seg, still)
        filters.append(chain)
        labels.append(label)

    # 底层直接用，其余按 transform 叠上去
    cur = labels[0]
    for i, (lay, label) in enumerate(zip(seg.layers[1:], labels[1:]), start=1):
        x = f"(W-w)*{round(lay.clip.transform.x, 4)}"
        y = _overlay_y(lay)
        nxt = f"o{i}"
        filters.append(f"[{cur}][{label}]overlay={x}:{y}[{nxt}]")
        cur = nxt

    args += ["-filter_complex", ";".join(filters), "-map", f"[{cur}]",
             "-t", f"{seg.duration}", "-r", str(fps)] + _VCODEC + \
            ["-an", f"{{out:{seg.index}}}"]
    return PlanStep(id=f"seg{seg.index}", args=args, produces=str(seg.index),
                    estSeconds=seg.duration, cacheKey=cache_key,
                    stage=f"合成第 {seg.index + 1} 段")


# ---------------------------------------------------------------- 字幕

def _ass_time(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _ass_color(hex_color: str) -> str:
    """#RRGGBB → ASS 的 &HBBGGRR&（ASS 是 BGR 序，写反了颜色就错）。"""
    c = (hex_color or "").lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return "&HFFFFFF&"
    return f"&H{c[4:6]}{c[2:4]}{c[0:2]}&".upper()


def build_ass(cues: list[Cue], style: SubtitleStyle, canvas: dict) -> str:
    """字幕轨 → ASS 文本。用 ASS 而非 SRT：描边、位置、字号都要精确控制。"""
    align = {"bottom": 2, "center": 5, "top": 8}.get(style.align, 2)
    head = (
        "[Script Info]\nScriptType: v4.00+\n"
        f"PlayResX: {canvas['w']}\nPlayResY: {canvas['h']}\n"
        "WrapStyle: 2\nScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, "
        "Bold, Alignment, MarginL, MarginR, MarginV, BorderStyle, Outline, Shadow\n"
        f"Style: Def,{style.font},{style.size},{_ass_color(style.color)},"
        f"{_ass_color(style.stroke)},0,{align},60,60,{style.marginV},1,{style.strokeWidth},0\n"
        f"Style: Em,{style.font},{int(style.size * 1.15)},{_ass_color(style.color)},"
        f"{_ass_color(style.stroke)},1,{align},60,60,{style.marginV},1,{style.strokeWidth},0\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Text\n"
    )
    lines = []
    for q in cues:
        text = (q.text or "").replace("\n", "\\N").replace("{", "(").replace("}", ")")
        lines.append(f"Dialogue: 0,{_ass_time(q.start)},{_ass_time(q.end)},"
                     f"{'Em' if q.emphasis else 'Def'},{text}")
    return head + "\n".join(lines) + "\n"


# ---------------------------------------------------------------- 总装

class PlanError(ValueError):
    """无法生成命令计划（消息面向使用者）。"""


def build_plan(g: RenderGraph, *, asset_versions: Optional[dict] = None,
               still_assets: Optional[set] = None) -> CommandPlan:
    """渲染图 → 命令计划。纯函数，不碰文件系统、不发网络请求。

    still_assets：哪些素材是静态图（由调用方按素材文件判定）。不传时与旧行为一致。
    """
    # 空占位槽必须挡在这里：否则会生成字面量 `{asset:None}` 塞进 ffmpeg 参数，
    # 云端要跑到执行时才炸，桌面端更是直接拿到一份不可执行的计划。
    if g.edl.has_placeholder():
        raise PlanError("时间轴上还有没填素材的空槽位，先补齐再导出")
    canvas = g.edl.canvas.model_dump()
    plan = CommandPlan(planVersion=PLAN_VERSION, canvas=canvas, duration=g.duration)

    seen: set[int] = set()
    for aid in g.asset_ids():
        if aid not in seen:
            seen.add(aid)
            plan.inputs.append(PlanInput(key=f"asset{aid}", kind="asset", assetId=aid))

    # 1) 逐段渲染
    for seg in g.segments:
        plan.steps.append(_segment_step(seg, canvas, seg.hash_key(canvas, asset_versions, still_assets),
                                        still_assets))

    if not g.segments:
        return plan

    # 2) 拼接：concat demuxer（各段编码参数一致，可 -c copy 无损快接）
    listing = "\n".join(f"file '{{out:{s.index}}}'" for s in g.segments) + "\n"
    plan.artifacts.append(PlanArtifact(key="concat", filename="concat.txt", content=listing))
    plan.steps.append(PlanStep(
        id="concat", produces="video",
        args=["-y", "-f", "concat", "-safe", "0", "-i", "{file:concat}",
              "-c", "copy", "{out:video}"],
        estSeconds=g.duration, stage="拼接分段"))

    cur = "video"

    # 3) 混音：多条音频轨按 volume/fade 混流后与画面合并
    audio = g.audio_clips
    if audio:
        args: list[str] = ["-y", "-i", f"{{out:{cur}}}"]
        chains, labels = [], []
        for i, (clip, _tid) in enumerate(audio, start=1):
            args += ["-ss", f"{clip.in_}", "-t", f"{round(clip.out - clip.in_, 6)}",
                     "-i", f"{{asset:{clip.assetId}}}"]
            ch = [f"volume={clip.volume}"]
            if clip.start > 0:
                ch.append(f"adelay={int(clip.start * 1000)}|{int(clip.start * 1000)}")
            if clip.fadeIn > 0:
                ch.append(f"afade=t=in:st={clip.start}:d={clip.fadeIn}")
            if clip.fadeOut > 0:
                end = clip.start + (clip.out - clip.in_)
                ch.append(f"afade=t=out:st={max(0, end - clip.fadeOut)}:d={clip.fadeOut}")
            chains.append(f"[{i}:a]{','.join(ch)}[a{i}]")
            labels.append(f"[a{i}]")
        if len(labels) > 1:
            chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0[aout]")
            out_label = "[aout]"
        else:
            out_label = labels[0]
        args += ["-filter_complex", ";".join(chains), "-map", "0:v", "-map", out_label,
                 "-c:v", "copy"] + _ACODEC + ["-shortest", "{out:av}"]
        plan.steps.append(PlanStep(id="audio", args=args, produces="av",
                                   estSeconds=g.duration, stage="混合配音"))
        cur = "av"

    # 4) 烧字幕（放最后：改一句字幕不必重渲画面）
    subs = g.subtitle_tracks
    if subs:
        t = subs[0]
        ass = build_ass(t.cues, t.style or SubtitleStyle(), canvas)
        plan.artifacts.append(PlanArtifact(key="subs", filename="subs.ass", content=ass))
        plan.steps.append(PlanStep(
            id="subtitle", produces="final",
            args=["-y", "-i", f"{{out:{cur}}}", "-vf", "ass={filterfile:subs}"]
            + _VCODEC + ["-c:a", "copy", "{out:final}"],
            estSeconds=g.duration, stage="烧录字幕"))
    else:
        plan.steps.append(PlanStep(
            id="finalize", produces="final",
            args=["-y", "-i", f"{{out:{cur}}}", "-c", "copy", "{out:final}"],
            estSeconds=1.0, stage="输出成片"))
    return plan


# ---------------------------------------------------------------- 安全断言

class PlanSecurityError(RuntimeError):
    """命令计划疑似含敏感信息，拒绝下发。"""


# 用带边界的模式，**不要用裸词**：字幕正文是用户可以随便写的，
# 裸词 "secret"/"password" 会把「Victoria Secret 平价替代」这种正常文案判成密钥，
# 导致渲染失败还退款，用户完全无法自救。
_SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}"),          # OpenAI/DashScope 风格 key
    re.compile(r"\bBearer\s+[A-Za-z0-9._\-]{8,}", re.I),
    re.compile(r"\bAuthorization\s*[:=]", re.I),
    re.compile(r"\baccess[_-]?key(_?id|_?secret)?\s*[:=]", re.I),
    re.compile(r"\bsecret[_-]?(key|access|id)\b", re.I),
    re.compile(r"\bpassword\s*[:=]", re.I),
    re.compile(r"[?&](token|signature|sign|accesskeyid)=", re.I),
    re.compile(r"\bX-DashScope", re.I),
)


def assert_no_secrets(plan: CommandPlan) -> None:
    """命令计划会公开下发给桌面端，这里兜底断言它不含密钥或签名 URL。

    **只扫服务端拼装的部分**（steps.args / inputs / artifacts 的文件名），
    **不扫 artifacts[].content** —— 那里是用户的字幕正文，扫它只会误伤。
    字幕内容里真正危险的只有「被当成 ffmpeg 参数注入」，那由 build_ass 的转义负责。
    """
    surfaces: list[str] = [repr(plan.canvas)]
    for i in plan.inputs:
        surfaces.append(f"{i.key}|{i.kind}|{i.assetId}")
    for a in plan.artifacts:
        surfaces.append(a.filename)          # 只看文件名，不看正文
    for step in plan.steps:
        surfaces.extend(step.args)
        surfaces.append(f"{step.id}|{step.produces}|{step.cacheKey}")

    for text in surfaces:
        for pat in _SECRET_PATTERNS:
            if pat.search(text):
                raise PlanSecurityError(
                    f"命令计划疑似包含敏感信息（命中 {pat.pattern}），不允许下发")
    for step in plan.steps:
        for a in step.args:
            if a.startswith(("http://", "https://")):
                raise PlanSecurityError(f"命令计划不得内联 URL：{a[:60]}")
