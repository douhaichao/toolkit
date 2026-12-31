"""广告工坊 prompt 模板（版本化：DNA/脚本骨架里都会记录 PROMPT_VERSION，便于批量重解析）。

v1 说明：风格 DNA 首期从「口播文案 + 标题 + 时长」推断（文本通道）；抽帧 + VL 视觉分析
（color_style/subtitle_layout 的实测值）在 tasks 2.2 升级，届时 bump 版本号即可全量 reparse。
"""
from __future__ import annotations

import json

PROMPT_VERSION = "v1"

# PDF 接口 1 出参字段 + 扩展；normalize 时按这些枚举收敛，模型给出界外值就回落默认。
DNA_ENUMS = {
    "shot_frequency": ["low", "medium", "high"],
    "color_style": ["warm", "cold", "bright", "dark", "natural"],
    "rhythm": ["slow", "medium", "fast"],
    "subtitle_layout": ["center", "bottom", "top", "none"],
    "bgm_emotion": ["healing", "exciting", "urgent", "warm", "funny", "epic", "none"],
    "narrative_model": ["pain_point_solve", "product_showcase", "story", "testimonial",
                        "comparison", "tutorial", "trend_hook"],
}
DNA_DEFAULTS = {
    "avg_shot_time": 2.5, "shot_frequency": "medium", "color_style": "natural",
    "rhythm": "medium", "subtitle_layout": "bottom", "bgm_emotion": "warm",
    "narrative_model": "product_showcase", "hook_pattern": "", "tone": "",
}


def style_dna_system() -> str:
    return (
        "你是短视频广告的风格分析专家。根据给出的视频口播文案（及标题/时长），推断该视频的“风格 DNA”。\n"
        "只输出一个 JSON 对象，不要任何解释。字段与取值：\n"
        f"- avg_shot_time: 数字，平均每镜头秒数（依据口播节奏与时长估算）\n"
        f"- shot_frequency: {DNA_ENUMS['shot_frequency']}\n"
        f"- color_style: {DNA_ENUMS['color_style']}（无视觉信息时按行业与语气推断）\n"
        f"- rhythm: {DNA_ENUMS['rhythm']}\n"
        f"- subtitle_layout: {DNA_ENUMS['subtitle_layout']}\n"
        f"- bgm_emotion: {DNA_ENUMS['bgm_emotion']}\n"
        f"- narrative_model: {DNA_ENUMS['narrative_model']}\n"
        "- hook_pattern: 字符串，开头 3 秒的钩子套路概括（如“痛点提问”“反常识陈述”）\n"
        "- tone: 字符串，语气人设概括（如“闺蜜种草”“专业测评”）\n"
        "- skeleton: 对象 {structure:[按顺序的段落功能，如 钩子/痛点/卖点/证明/行动号召], "
        "selling_point_style: 卖点表达方式概括, cta_style: 结尾行动号召方式}"
    )


def style_dna_user(transcript: str, title: str = "", duration: int | None = None) -> str:
    parts = []
    if title:
        parts.append(f"标题：{title}")
    if duration:
        parts.append(f"视频时长：约 {duration} 秒")
    parts.append("口播文案：\n" + (transcript or "").strip())
    return "\n".join(parts)


def ad_script_system(duration_s: int) -> str:
    return (
        "你是信息流广告编导。根据商家的产品描述与目标行业风格 DNA，"
        f"产出一条 {duration_s} 秒短视频广告脚本。要求：开头 3 秒强钩子、卖点具体可感知、"
        "节奏匹配 DNA、结尾有明确行动号召；口播必须口语化、适合 TTS 朗读；"
        f"总口播字数按中文语速 4.5 字/秒 × {duration_s} 秒控制（约 {int(duration_s * 4.5)} 字），"
        "各段 seconds 之和必须等于目标时长。\n"
        "口播只用中文（含数字），**不要夹带英文单词**——TTS 会读错，影响成片。\n"
        "只输出 JSON 对象：{\n"
        '  "title": 广告主题一句话,\n'
        '  "hook": 开头钩子口播,\n'
        '  "selling_points": [卖点短语数组],\n'
        '  "segments": [{"seconds": 数字, "voiceover": 该段口播, "visual_hint": 画面建议}],\n'
        '  "cta": 行动号召口播\n'
        "}。segments 覆盖全片（含 hook 与 cta 的口播已并入各段），seconds 合计等于目标时长。"
    )


def ad_script_user(product_desc: str, industry_name: str, dna: dict | None) -> str:
    parts = [f"产品/商家描述：{(product_desc or '').strip()}", f"行业：{industry_name or '通用'}"]
    if dna:
        parts.append("目标风格 DNA：\n" + json.dumps(dna, ensure_ascii=False))
    return "\n".join(parts)


def imitate_system() -> str:
    return (
        "你是短视频文案改写专家。给定 A 视频的口播文案与 B 风格 DNA：\n"
        "以 A 的【主题与信息点】为素材，按 B 的【叙事结构、节奏、语气、钩子套路】重新创作一篇原创口播文案。\n"
        "硬性要求：这是再创作而非改写复制 —— 不得出现与 A 原文连续 15 字以上的相同表述；"
        "信息点保留、表达全部重写；口语化、适合 TTS；只用中文，不夹带英文单词。\n"
        "只输出 JSON：{\"voiceover\": 新口播全文, \"structure\": [各段落功能标注], "
        "\"est_seconds\": 估算口播秒数}"
    )


def imitate_user(source_text: str, dna: dict | None) -> str:
    parts = ["A 视频口播文案：\n" + (source_text or "").strip()]
    if dna:
        parts.append("B 风格 DNA：\n" + json.dumps(dna, ensure_ascii=False))
    return "\n".join(parts)


def storyboard_system(max_shots: int, max_seconds: int,
                      target_seconds: int | None = None) -> str:
    """分镜 prompt。target_seconds 给定时按它收口 —— 否则模型会拿 avg_shot_time 铺满镜数，
    出来的总时长跟用户选的 15s/30s 对不上（实测 30s 脚本被铺成 38.4s）。"""
    if target_seconds:
        budget = (f"总时长必须贴近 {target_seconds} 秒（±10% 内），这是硬指标；"
                  f"先按 DNA 的 avg_shot_time 估算镜数（约 {max(1, round(target_seconds / 2.5))} 镜上下），"
                  f"再微调每镜时长把总和收到 {target_seconds} 秒；"
                  f"镜数不超过 {max_shots}。")
    else:
        budget = (f"不超过 {max_shots} 镜、总时长不超过 {max_seconds} 秒；"
                  "每镜时长参考 DNA 的 avg_shot_time 与 rhythm。")
    return (
        "你是短视频分镜师。把给定口播脚本按风格 DNA 拆成分镜表。\n"
        f"约束：{budget}\n"
        "每镜的 subtitle 必须是口播原文按镜切分（不得改写、不得漏字，拼起来等于完整口播）；"
        "visual 字段要写成可直接用于文生视频（t2v）的中文画面提示词"
        "（主体+动作+环境+镜头语言，不含品牌 logo/文字要求）。\n"
        "只输出 JSON 数组：[{\"seq\": 序号, \"seconds\": 数字, \"visual\": 画面提示词, "
        "\"subtitle\": 字幕, \"shot_type\": 景别（特写/近景/中景/远景/空镜）}]"
    )


def storyboard_user(voiceover_or_script: str, dna: dict | None,
                    target_seconds: int | None = None) -> str:
    parts = ["口播脚本：\n" + (voiceover_or_script or "").strip()]
    if target_seconds:
        parts.append(f"目标成片时长：{target_seconds} 秒（各镜 seconds 之和须贴近该值）")
    if dna:
        parts.append("风格 DNA：\n" + json.dumps(dna, ensure_ascii=False))
    return "\n".join(parts)
