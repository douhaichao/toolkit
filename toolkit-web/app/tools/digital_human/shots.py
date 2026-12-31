"""分镜与图片附件的确定性规则（纯函数，无 IO）。

这里是「哪张图放进哪一镜」的唯一实现：提示词解析（llm_gateway）和合成计划（/api/dh/plan）
都调这里，三端客户端只展示与微调结果，不各写一份分配逻辑。

附件编号 = 本次附件列表的顺序（从 1 开始），用户在提示词里写 `@图N` 引用。模型只负责
把台词、动作按镜头拆开，**不负责分配没被引用的图**——那件事不可控也不可测，交给 assign()。
见 openspec/changes/add-dh-image-attachments/design.md §4–§8。
"""
from __future__ import annotations

import math
import re

MENTION = re.compile(r"@图(\d{1,3})")
LAYOUTS = ("pip_top", "split", "fullscreen")
# 版式需要人物给图片让位置时，生成阶段要加留白约束；全屏切入不需要
FRAMED_LAYOUTS = ("pip_top", "split")
# 镜头动作或备注里出现这些词，才算「适合放截图」的候选镜头（design §7）
CANDIDATE_WORDS = ("截图", "插入", "界面", "演示", "展示", "指向", "画面上方", "后期")
QUOTES = "\"'“”‘’「」『』"
MIN_SECONDS_PER_IMAGE = 1.0
MAX_SHOTS = 100


class ShotError(ValueError):
    """分镜或引用不成立。上层转 422（计划）或 502（模型输出不合格）。"""


def label(index: int) -> str:
    return f"图{index}"


def mentions(text: str) -> list[int]:
    return [int(m) for m in MENTION.findall(text or "")]


def strip_mentions(text: str) -> str:
    """去掉 `@图N` 标记。口播里不能把「@图2」念出来，发给模型的文本也不能留着它。"""
    return re.sub(r"[ \t]{2,}", " ", MENTION.sub("", text or ""))


def check_mentions(texts: list[str], count: int) -> None:
    for text in texts:
        for n in mentions(text):
            if not 1 <= n <= count:
                raise ShotError(f"@图{n} 没有对应的附件，请检查提示词里的图片引用")


def rewrite_mentions(text: str, mapping: dict[str, str]) -> str:
    """按 {图N: 替换文本} 改写 `@图N`；不在映射里的引用直接剥离。"""
    return re.sub(r"[ \t]{2,}", " ",
                  MENTION.sub(lambda m: mapping.get(label(int(m.group(1))), ""), text or ""))


def clean_line(line: str) -> str:
    return strip_mentions(str(line or "")).strip().strip(QUOTES).strip()


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _seconds(value, field: str, index: int) -> float | None:
    if value is None or value == "":
        return None
    try:
        sec = float(value)
    except (TypeError, ValueError):
        raise ShotError(f"第{index}镜的{field}时间不合法") from None
    if not math.isfinite(sec) or sec < 0 or sec > 600:
        raise ShotError(f"第{index}镜的{field}时间不合法")
    return round(sec, 2)


def _times(shot: dict, index: int) -> tuple[float | None, float | None]:
    start, end = _seconds(shot.get("start"), "开始", index), _seconds(shot.get("end"), "结束", index)
    if start is not None and end is not None and end <= start:
        return None, None
    return start, end


def normalize_model_shots(raw: list, *, source: str, count: int) -> list[dict]:
    """校验模型拆出来的分镜。

    - 每个 `line` 去掉引号与 `@图N` 后必须是原文（同样去掉 `@图N`）的连续子串——
      模型可以拆、不能改一个字；台词分散在表格各行也能逐行通过。
    - `images` 只留原文里真实出现过、没越界、没分给前面镜头的 `@图N`，凭空加的丢弃。
    """
    if not isinstance(raw, list) or not raw or len(raw) > MAX_SHOTS:
        raise ShotError("模型返回的分镜格式不正确")
    plain = strip_mentions(source)
    mentioned = {label(n) for n in mentions(source) if 1 <= n <= count}
    taken: set[str] = set()
    out = []
    for i, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise ShotError("模型返回的分镜格式不正确")
        line = clean_line(item.get("line"))
        if line and line not in plain:
            raise ShotError("模型改写了口播原文")
        images = []
        for name in item.get("images") or []:
            name = str(name).lstrip("@").strip()
            if name in mentioned and name not in taken:
                images.append(name)
                taken.add(name)
        start, end = _times(item, i)
        out.append({"index": i, "start": start, "end": end,
                    "action": str(item.get("action") or "").strip()[:500],
                    "note": str(item.get("note") or "").strip()[:200],
                    "line": line, "images": images, "layout": None})
    if not any(s["line"] for s in out):
        raise ShotError("模型未能识别口播内容")
    return out


def single_shot(script: str, source: str, count: int) -> dict:
    """没有分镜结构的提示词：整段就是一镜，引用到的图都归它。"""
    seen: list[str] = []
    for n in mentions(source):
        if 1 <= n <= count and label(n) not in seen:
            seen.append(label(n))
    return {"index": 1, "start": None, "end": None, "action": "", "note": "",
            "line": script, "images": seen, "layout": None}


def _is_candidate(shot: dict) -> bool:
    text = f"{shot.get('action') or ''}{shot.get('note') or ''}"
    return any(w in text for w in CANDIDATE_WORDS)


def _duration(shot: dict) -> float | None:
    if shot.get("start") is None or shot.get("end") is None:
        return None
    return float(shot["end"]) - float(shot["start"])


def _blocks(n: int, weights: list[float]) -> list[int]:
    """最大余数法把 n 张图按权重分成连续的块；余数相同按镜头先后。"""
    total = sum(weights)
    quotas = [n * w / total for w in weights]
    sizes = [math.floor(q) for q in quotas]
    order = sorted(range(len(weights)), key=lambda i: (-(quotas[i] - sizes[i]), i))
    for i in order[: n - sum(sizes)]:
        sizes[i] += 1
    return sizes


def _default_layout(shot: dict) -> str:
    return "fullscreen" if "全屏" in f"{shot.get('action') or ''}{shot.get('note') or ''}" else "pip_top"


def assign(shots: list[dict], attachments: list[dict]) -> dict:
    """把没被 `@图N` 引用的「画面插入」图分到候选镜头（design §7）。

    attachments: [{label, role, note}]，顺序即编号。返回 {shots, unassigned, hints}；
    shots 中每镜多出 auto_images（自动分配的那几张，供界面标注「自动」）。
    """
    inserts = [a["label"] for a in attachments if a.get("role") == "insert"]
    out = []
    for shot in shots:
        # 镜头里只放「画面插入」的图；参考图的 @ 引用只影响生成提示词，不占画面
        images = [x for x in shot.get("images") or [] if x in inserts]
        out.append({**shot, "images": images, "auto_images": []})
    placed = {x for s in out for x in s["images"]}
    pending = [x for x in inserts if x not in placed]
    candidates = [s for s in out if _is_candidate(s)]
    unassigned: list[str] = []
    if pending and candidates:
        durations = [_duration(s) for s in candidates]
        weights = durations if all(d and d > 0 for d in durations) else [1.0] * len(candidates)
        cursor = 0
        for shot, size in zip(candidates, _blocks(len(pending), weights)):
            block = pending[cursor: cursor + size]
            cursor += size
            shot["images"] += block
            shot["auto_images"] = block
    else:
        unassigned = pending
    hints = []
    for shot in out:
        if shot["images"] and shot.get("layout") not in LAYOUTS:
            shot["layout"] = _default_layout(shot)
        if not shot["images"]:
            shot["layout"] = None
        seconds = _duration(shot)
        if shot["images"] and seconds is not None and seconds / len(shot["images"]) < MIN_SECONDS_PER_IMAGE:
            hints.append(f"第{shot['index']}镜每张图预计停留不足 1 秒，可能看不清")
    hints += [f"{x} 没有找到合适的镜头，请在对照表里指定" for x in unassigned]
    return {"shots": out, "unassigned": unassigned, "hints": hints}


def validate_plan_shots(shots: list[dict], *, script: str, attachments: list[dict]) -> list[dict]:
    """计划阶段重新校验客户端提交的分镜——客户端结果不被信任（spec dh-shot-binding）。"""
    out = validate_placement(shots, attachments)
    if out and _squash("".join(s["line"] for s in out)) != _squash(strip_mentions(script)):
        raise ShotError("分镜台词与口播文案不一致，请重新解析提示词")
    return out


def validate_placement(shots: list[dict], attachments: list[dict]) -> list[dict]:
    """只校验「哪张图放哪一镜、什么版式」：引用存在、只放插入图、每张只出现一次。

    合成接口用它——那时台词已在计划阶段校验过，成片也生成完了，没有原文可比。
    """
    if not shots:
        return []
    if len(shots) > MAX_SHOTS:
        raise ShotError(f"分镜最多 {MAX_SHOTS} 个")
    roles = {a["label"]: a.get("role") for a in attachments}
    seen: set[str] = set()
    out = []
    for i, shot in enumerate(shots, start=1):
        images = []
        for name in shot.get("images") or []:
            if name not in roles:
                raise ShotError(f"{name} 没有对应的附件")
            if roles[name] != "insert":
                raise ShotError(f"{name} 是参考生成图片，不能放进镜头画面")
            if name in seen:
                raise ShotError(f"{name} 被放进了多个镜头")
            seen.add(name)
            images.append(name)
        start, end = _times(shot, i)
        layout = shot.get("layout")
        if images and layout not in LAYOUTS:
            layout = "pip_top"
        out.append({"index": i, "start": start, "end": end,
                    "action": str(shot.get("action") or "").strip()[:500],
                    "note": str(shot.get("note") or "").strip()[:200],
                    "line": clean_line(shot.get("line")), "images": images,
                    "layout": layout if images else None})
    return out


def unplaced(shots: list[dict], attachments: list[dict]) -> list[str]:
    placed = {x for s in shots for x in s.get("images") or []}
    return [a["label"] for a in attachments if a.get("role") == "insert" and a["label"] not in placed]
