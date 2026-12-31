"""广告脚本生成 / A+B 文案适配（一律用户买单：user_chat 钱包闭环）。"""
from __future__ import annotations

from app.tools.ad_studio import prompts
from app.tools.ad_studio.services.ai_client import AiError, parse_json, user_chat

__all__ = ["AiError", "gen_ad_script", "adapt_copy"]

AD_DURATIONS = (15, 30)


def gen_ad_script(session, user, product_desc: str, industry_name: str,
                  dna: dict | None, duration_s: int = 30) -> tuple[dict, float]:
    """产品描述 + 行业/DNA → 结构化广告脚本。返回 (script_json, cost)。"""
    duration_s = duration_s if duration_s in AD_DURATIONS else 30
    res = user_chat(session, user, prompts.ad_script_system(duration_s),
                    prompts.ad_script_user(product_desc, industry_name, dna),
                    temperature=0.8, title="广告工坊 · 广告脚本")
    script = parse_json(res.get("content", ""))
    if not isinstance(script, dict) or not script.get("segments"):
        raise AiError("脚本生成结果缺少 segments，请重试")
    script["duration_s"] = duration_s
    return script, float(res.get("cost") or 0)


def adapt_copy(session, user, source_text: str, dna: dict | None) -> tuple[dict, float]:
    """A 文案 + B 风格 → 原创适配口播。返回 ({voiceover, structure, est_seconds}, cost)。"""
    res = user_chat(session, user, prompts.imitate_system(),
                    prompts.imitate_user(source_text, dna),
                    temperature=0.8, title="广告工坊 · 风格仿写")
    out = parse_json(res.get("content", ""))
    if not isinstance(out, dict) or not (out.get("voiceover") or "").strip():
        raise AiError("仿写结果缺少 voiceover，请重试")
    return out, float(res.get("cost") or 0)
