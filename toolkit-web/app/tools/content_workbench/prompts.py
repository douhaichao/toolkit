"""爆款工作台 Prompt 三层组装（服务端，模板与拼装逻辑不下发前端）。

system = 固定底线规范（合规 + JSON 输出结构约定）
user   = 体裁模板 template_text + 素材块（按模式组装）+ 用户附加要求
模式：single 单条改写 / fusion 多条融合 / imitate 仿写（首条素材=风格骨架）/ refine 对话式微调。
"""
from __future__ import annotations

import json
import re

SYSTEM_BASE = (
    "你是资深全网内容创作者与新媒体运营专家，擅长把素材重新创作成各平台的爆款文案。\n"
    "合规底线（必须遵守）：\n"
    "- 不编造事实、数据与个人经历；素材中没有的信息不虚构；不夸大功效，不做违法违规承诺。\n"
    "- 不输出违法、低俗、歧视或涉敏内容；避免「最/第一/绝对/100%」等广告法绝对化用语。\n"
    "- 产出必须是对素材主题与信息点的重新创作，禁止逐句照抄原文。\n"
    "输出格式（必须严格遵守）：只输出一个 JSON 对象，不要 markdown 代码块围栏，不要任何解释文字：\n"
    '{"title": "标题", "body": "正文", "tags": ["标签1", "标签2"]}\n'
    "body 内的换行用 \\n 表示；tags 为不带 # 号的话题词数组。"
)


def _item_block(idx: int, it: dict, label: str = "素材") -> str:
    title = (it.get("title") or "").strip()
    content = (it.get("content") or "").strip()
    plat = (it.get("platform") or "").strip()
    head = f"【{label}{idx}】" + (f"（来源平台：{plat}）" if plat else "")
    return f"{head}\n标题：{title}\n内容：\n{content}"


def build_generate(template_text: str, items: list[dict], mode: str,
                   topic: str = "", extra: str = "") -> str:
    """首次生成 / 转体裁的 user 块。items 为素材快照 [{title, content, platform}]。"""
    parts: list[str] = [template_text.strip()]
    if mode == "fusion":
        parts.append(f"\n创作方式：综合以下 {len(items)} 条素材的主题与信息点，融合创作 1 篇全新内容"
                     "（取各自亮点，去重去矛盾，形成统一主线）。")
        parts += [_item_block(i + 1, it) for i, it in enumerate(items)]
    elif mode == "imitate":
        parts.append("\n创作方式：仿写。第一步：提取【风格骨架】的开头钩子类型、结构套路、句式节奏、"
                     "语气人设与标签习惯；第二步：完全按这套骨架，围绕给定的新主题重新创作"
                     "（只学写法，不搬内容——骨架素材里的具体事实/数据一概不得出现在产出中）。")
        parts.append(_item_block(1, items[0], label="风格骨架"))
        if topic.strip():
            parts.append(f"【新主题】\n{topic.strip()}")
        if len(items) > 1:
            parts.append(_item_block(2, items[1], label="新主题信息源"))
    else:  # single
        parts.append("\n创作方式：基于以下素材的主题与信息点改写创作（重新组织表达，不逐句照抄）。")
        parts.append(_item_block(1, items[0]))
    if extra.strip():
        parts.append(f"【附加要求】\n{extra.strip()}")
    return "\n\n".join(parts)


def build_refine(template_text: str, prev_content: dict, instruction: str) -> str:
    """对话式微调：在父版本全文基础上按指令修改，体裁不变。"""
    prev = json.dumps(prev_content, ensure_ascii=False)
    return "\n\n".join([
        template_text.strip(),
        "创作方式：在【当前版本】基础上按【修改要求】调整重写，保持体裁与整体主题不变，"
        "未被要求修改的优点尽量保留。",
        f"【当前版本】\n{prev}",
        f"【修改要求】\n{instruction.strip()}",
    ])


_FENCE_RE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$", re.M)


def parse_output(raw: str) -> dict:
    """解析模型产出为 {title, body, tags[]}；失败降级 {body: 原文}——已计费内容必须交付。"""
    text = (raw or "").strip()
    candidate = _FENCE_RE.sub("", text).strip()
    # 容错：截取首个 { 到最后一个 } 之间的内容再解析
    if not candidate.startswith("{"):
        a, b = candidate.find("{"), candidate.rfind("}")
        if a >= 0 and b > a:
            candidate = candidate[a:b + 1]
    try:
        data = json.loads(candidate)
        if not isinstance(data, dict):
            raise ValueError("not a dict")
        title = str(data.get("title") or "").strip()
        body = str(data.get("body") or "").strip()
        tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()]
        if not body:
            raise ValueError("empty body")
        return {"title": title, "body": body, "tags": tags[:12]}
    except Exception:  # noqa: BLE001  非法 JSON → 纯文本降级
        return {"title": "", "body": text, "tags": []}
