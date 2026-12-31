"""插图时间窗：按台词实际说出来的时间放图（add-dh-insert-compose design §4）。纯函数，可单测。

Wan 3.0 自己决定时长和节奏——分镜表写 10 秒，实际可能是 16 秒——所以不能按分镜表的秒数放图。
做法：拿成片的语音识别结果（fun-asr 句级 begin_time/end_time，毫秒），把每镜台词在识别文本里
按顺序找出来，换算成起止时间；某镜找不到（口误、模型加词）就只对这一镜按分镜秒数等比缩放。
"""
from __future__ import annotations

import difflib
import re
import unicodedata

PAD_BEFORE = 0.2      # 台词开始前 0.2 秒先出图，人眼跟得上
PAD_AFTER = 0.3       # 台词说完再停 0.3 秒
MATCH_THRESHOLD = 0.6  # 台词字符至少 60% 在识别文本里按顺序找到，才算对上
MIN_BLOCK = 2          # 短于 2 个字的零碎匹配不算数，免得「的」「了」把区间拉歪


def normalize(text: str) -> str:
    """去标点空白、全角转半角、英文小写——识别结果和台词的标点、空格经常不一致。"""
    text = unicodedata.normalize("NFKC", text or "").lower()
    return "".join(ch for ch in text if ch.isalnum())


def char_times(sentences: list[dict]) -> tuple[str, list[tuple[float, float]]]:
    """识别句子 → (规范化文本, 每个字的起止秒)。句内按字均分时间（句级时间戳的精度就到这）。"""
    text, spans = [], []
    for s in sentences or []:
        chars = normalize(str(s.get("text") or ""))
        begin, end = s.get("begin_time"), s.get("end_time")
        if not chars or not isinstance(begin, (int, float)) or not isinstance(end, (int, float)) or end <= begin:
            continue
        step = (end - begin) / 1000.0 / len(chars)
        for i, ch in enumerate(chars):
            text.append(ch)
            spans.append((begin / 1000.0 + i * step, begin / 1000.0 + (i + 1) * step))
    return "".join(text), spans


def _find(hay: str, needle: str, cursor: int) -> tuple[int, int, float] | None:
    """在 hay[cursor:] 里按顺序找 needle，返回 (起, 止(含), 命中率)。"""
    window = hay[cursor: cursor + len(needle) * 2 + 40]
    if not window or not needle:
        return None
    blocks = [b for b in difflib.SequenceMatcher(None, window, needle, autojunk=False).get_matching_blocks()
              if b.size >= MIN_BLOCK]
    if not blocks:
        return None
    ratio = sum(b.size for b in blocks) / len(needle)
    return cursor + blocks[0].a, cursor + blocks[-1].a + blocks[-1].size - 1, ratio


def _fallback(shots: list[dict], duration: float) -> dict[int, tuple[float, float]]:
    """分镜秒数等比缩放到实际时长；分镜没写秒数就按镜头数均分。"""
    declared = max([float(s["end"]) for s in shots if s.get("end") is not None] or [0.0])
    out = {}
    for i, s in enumerate(shots):
        if declared > 0 and s.get("start") is not None and s.get("end") is not None:
            k = duration / declared
            out[s["index"]] = (float(s["start"]) * k, float(s["end"]) * k)
        else:
            out[s["index"]] = (duration * i / len(shots), duration * (i + 1) / len(shots))
    return out


def align(shots: list[dict], sentences: list[dict], duration: float) -> dict:
    """每镜的起止秒。返回 {"windows": {镜号: (起, 止)}, "fallback": [镜号], "warnings": [...]}。

    只有台词的镜头参与匹配；没台词的镜头夹在前后两镜之间。识别结果为空时全片回退。
    """
    duration = max(0.1, float(duration or 0))
    fallback = _fallback(shots, duration)
    text, spans = char_times(sentences)
    if not text:
        return {"windows": fallback, "fallback": [s["index"] for s in shots],
                "warnings": ["未能按台词对齐，已按分镜时间估算插图位置"]}
    windows, missed, cursor = {}, [], 0
    for s in shots:
        needle = normalize(s.get("line") or "")
        if not needle:
            continue
        hit = _find(text, needle, cursor)
        if hit and hit[2] >= MATCH_THRESHOLD:
            windows[s["index"]] = (spans[hit[0]][0], spans[hit[1]][1])
            cursor = hit[1] + 1
        else:
            missed.append(s["index"])
            windows[s["index"]] = fallback[s["index"]]
    # 没台词的镜头：夹在前一镜结束与后一镜开始之间
    ordered = [s["index"] for s in shots]
    for i, idx in enumerate(ordered):
        if idx in windows:
            continue
        prev_end = next((windows[j][1] for j in reversed(ordered[:i]) if j in windows), None)
        next_start = next((windows[j][0] for j in ordered[i + 1:] if j in windows), None)
        start = prev_end if prev_end is not None else fallback[idx][0]
        end = next_start if next_start is not None else fallback[idx][1]
        windows[idx] = (start, end) if end > start else fallback[idx]
    warnings = [f"第{i}镜的台词没能在成片里对上，已按分镜时间估算" for i in missed]
    return {"windows": windows, "fallback": missed, "warnings": warnings}


def image_windows(shots: list[dict], windows: dict, duration: float) -> list[dict]:
    """把每镜的时间窗加上前后留白、按张数等分给这镜的插图，并消掉相邻窗口的重叠。"""
    items = []
    for s in shots:
        images = s.get("images") or []
        if not images or s["index"] not in windows:
            continue
        start, end = windows[s["index"]]
        start, end = max(0.0, start - PAD_BEFORE), min(duration, end + PAD_AFTER)
        if end <= start:
            continue
        step = (end - start) / len(images)
        for i, label in enumerate(images):
            items.append({"label": label, "shot": s["index"], "layout": s.get("layout") or "pip_top",
                          "start": start + i * step, "end": start + (i + 1) * step})
    items.sort(key=lambda x: x["start"])
    for prev, cur in zip(items, items[1:]):
        if cur["start"] < prev["end"]:
            cur["start"] = prev["end"]       # 前后两张不叠在同一时刻（会挡在同一个位置上）
    out = [x for x in items if x["end"] - x["start"] >= 0.2]
    for x in out:
        x["start"], x["end"] = round(x["start"], 2), round(x["end"], 2)
    return out
