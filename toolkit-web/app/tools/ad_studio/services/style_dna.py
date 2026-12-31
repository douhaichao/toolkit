"""风格 DNA 解析（v1：文本通道 —— 口播文案+标题+时长 → LLM 推断）。

两条计费通道：
  - 运营入库/重解析：平台买单（system_chat，官方 Key 直调）；
  - 用户自选视频 B 现场解析：用户买单（user_chat，钱包预扣结算）。

抽帧 + VL 视觉实测（color_style/subtitle_layout 的真实值）为 tasks 2.2 升级项，
升级时 bump prompts.PROMPT_VERSION 并用 admin reparse 全量刷新。
"""
from __future__ import annotations

from typing import Optional

from app.tools.ad_studio import prompts
from app.tools.ad_studio.services.ai_client import AiError, parse_json, system_chat, user_chat

__all__ = ["AiError", "infer_dna_platform", "infer_dna_user", "normalize_dna"]


def normalize_dna(raw: dict) -> tuple[dict, dict]:
    """把模型输出收敛成 (dna, skeleton)：枚举字段界外值回落默认；skeleton 单独拆出。"""
    raw = raw if isinstance(raw, dict) else {}
    dna: dict = {}
    for k, default in prompts.DNA_DEFAULTS.items():
        v = raw.get(k, default)
        allowed = prompts.DNA_ENUMS.get(k)
        if allowed and v not in allowed:
            v = default
        dna[k] = v
    try:
        dna["avg_shot_time"] = round(float(dna.get("avg_shot_time") or 2.5), 2)
    except (TypeError, ValueError):
        dna["avg_shot_time"] = 2.5
    dna["prompt_version"] = prompts.PROMPT_VERSION
    skeleton = raw.get("skeleton") if isinstance(raw.get("skeleton"), dict) else {}
    return dna, skeleton


def infer_dna_platform(transcript: str, title: str = "",
                       duration: Optional[int] = None) -> tuple[dict, dict, int]:
    """平台买单解析（运营入库/重解析）。返回 (dna, skeleton, total_tokens)；失败抛 AiError。"""
    content, tokens = system_chat(prompts.style_dna_system(),
                                  prompts.style_dna_user(transcript, title, duration),
                                  temperature=0.3)
    dna, skeleton = normalize_dna(parse_json(content))
    return dna, skeleton, tokens


def infer_dna_user(session, user, transcript: str, title: str = "",
                   duration: Optional[int] = None) -> tuple[dict, dict, float]:
    """用户买单解析（自选视频 B）。返回 (dna, skeleton, cost)；余额不足等由 chat_service 抛错。"""
    res = user_chat(session, user, prompts.style_dna_system(),
                    prompts.style_dna_user(transcript, title, duration),
                    temperature=0.3, title="广告工坊 · 风格解析")
    dna, skeleton = normalize_dna(parse_json(res.get("content", "")))
    return dna, skeleton, float(res.get("cost") or 0)
