"""风格蒸馏（M2）：样本 → LLM 提炼结构化风格卡 JSON → 模板化渲染 skill_prompt。

卡片是唯一可编辑的数据源，skill_prompt 恒由 render_skill(card) 渲染（不手改渲染产物）。
计费复用 chat_complete（操作者=管理员钱包），无新计费代码。
"""
from __future__ import annotations

import json
import re

DISTILL_SYSTEM = (
    "你是资深新媒体内容分析师，任务是从一位创作者的多条代表作中，提炼出可复用的**抽象写作风格特征**。\n"
    "要求：\n"
    "- 只提炼写法层面的共性（语气、结构、节奏、习惯），不要复述样本的具体内容/事实/数据。\n"
    "- suggest_name 是这套风格的匿名名称（格式如「萌宠治愈系·图文」「毒舌测评·口播」），"
    "**绝对不能包含任何真人姓名、账号名、昵称或其谐音**。\n"
    "- few_shot 从样本中精选 2~3 个最能体现风格的**短段落**（每段 ≤80 字），用于示范句式与语气。\n"
    "输出格式（必须严格遵守）：只输出一个 JSON 对象，不要 markdown 围栏、不要解释：\n"
    "{\n"
    '  "suggest_name": "风格名（不含真人姓名）",\n'
    '  "persona": "语气人设（是谁在说话、什么态度、与读者什么关系）",\n'
    '  "hooks": "开头钩子模式（前 1~2 句怎么抓人，列出常用套路）",\n'
    '  "rhythm": "句式节奏（长短句、换行、口头禅、标点习惯）",\n'
    '  "structure": "结构套路（内容如何组织展开、如何收尾）",\n'
    '  "emoji_habits": "emoji 与符号使用习惯（无则写 无）",\n'
    '  "tag_habits": "话题标签习惯（数量、类型；无则写 无）",\n'
    '  "taboo": "禁忌——写成什么样就不像这个风格了",\n'
    '  "few_shot": ["精选摘录段落1", "精选摘录段落2"]\n'
    "}"
)


def build_distill_user(samples: list[dict]) -> str:
    """样本块：按序号排列的标题+正文。samples: [{title, content}]"""
    parts = [f"以下是同一位创作者的 {len(samples)} 条代表作，请提炼风格卡片："]
    for i, sm in enumerate(samples, 1):
        title = (sm.get("title") or "").strip()
        content = (sm.get("content") or "").strip()[:2000]   # 单条截断，控总量
        parts.append(f"【样本{i}】\n标题：{title}\n正文：\n{content}")
    return "\n\n".join(parts)


_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$", re.M)

CARD_KEYS = ("suggest_name", "persona", "hooks", "rhythm", "structure",
             "emoji_habits", "tag_habits", "taboo", "few_shot")


def parse_card(raw: str) -> dict:
    """解析蒸馏产出为卡片 dict；不可解析抛 ValueError（上层按失败退款语义处理）。"""
    text = _FENCE_RE.sub("", (raw or "").strip()).strip()
    if not text.startswith("{"):
        a, b = text.find("{"), text.rfind("}")
        if a >= 0 and b > a:
            text = text[a:b + 1]
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("蒸馏产出不是 JSON 对象")
    card = {k: data.get(k) for k in CARD_KEYS}
    if not str(card.get("persona") or "").strip():
        raise ValueError("蒸馏产出缺少 persona 字段")
    few = card.get("few_shot") or []
    card["few_shot"] = [str(x).strip()[:200] for x in few if str(x).strip()][:3]
    for k in CARD_KEYS:
        if k != "few_shot":
            card[k] = str(card.get(k) or "").strip()
    return card


def render_skill(card: dict) -> str:
    """卡片 → 生成用 system 注入段（单一渲染模板；编辑卡片保存时重渲染）。"""
    lines = [
        "你要完全模仿以下写作风格进行创作（只学写法，不得照搬示例中的具体内容/事实）：",
        f"【语气人设】{card.get('persona', '')}",
        f"【开头钩子】{card.get('hooks', '')}",
        f"【句式节奏】{card.get('rhythm', '')}",
        f"【结构套路】{card.get('structure', '')}",
    ]
    if (card.get("emoji_habits") or "").strip() not in ("", "无"):
        lines.append(f"【emoji/符号习惯】{card['emoji_habits']}")
    if (card.get("tag_habits") or "").strip() not in ("", "无"):
        lines.append(f"【标签习惯】{card['tag_habits']}")
    if (card.get("taboo") or "").strip():
        lines.append(f"【禁忌·避免这样写】{card['taboo']}")
    few = card.get("few_shot") or []
    if few:
        lines.append("【风格示例（只学句式与语气，禁止搬内容）】")
        lines += [f"- {x}" for x in few]
    return "\n".join(lines)
