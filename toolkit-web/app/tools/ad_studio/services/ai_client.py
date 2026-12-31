"""广告成片工坊的大模型调用与 JSON 解析。

两条计费通道，别混：
  - `system_chat()`：运营维护样板的 DNA 解析，平台买单，用官方 Key 直调。
  - `user_chat()`：用户发起的风格解析、脚本与分镜生成，复用既有
    ai_proxy.chat_service 的「预扣 → 调用 → 按实际 tokens 结算」闭环。

日志与返回值都不含 Key（chat_service.official_key 只在请求头里出现一次）。
"""
from __future__ import annotations
from app.core.secret_guard import model_url, safe_json


import json
import re
from typing import Any

import httpx
from fastapi import HTTPException

from app.tools.ai_proxy.chat_service import CHAT_TIMEOUT, COMPAT_BASE, official_key
from app.core import settings_store as store
from app.core.config import settings

_JSON_BLOCK = re.compile(r"```(?:json)?\s*(.+?)\s*```", re.S)


class AiError(Exception):
    """模型调用失败（已包含可展示的原因）。"""


def _chat_model(model: str) -> str:
    return (model or "").strip() or store.get_str(
        "wb_default_chat_model", settings.wb_default_chat_model) or "qwen-plus"


def system_chat(system: str, user_text: str, *, model: str = "", temperature: float = 0.6,
                max_input: int = 24000) -> tuple[str, int]:
    """平台侧调用，返回 (正文, total_tokens)。失败抛 AiError，由调用方落 error_message。"""
    model = _chat_model(model).strip()
    text = (user_text or "").strip()[:max_input]
    if not text:
        raise AiError("输入为空")
    try:
        key = official_key()
    except HTTPException as e:      # 官方 Key 未配置
        raise AiError(str(e.detail)) from e
    messages = []
    if (system or "").strip():
        messages.append({"role": "system", "content": system.strip()})
    messages.append({"role": "user", "content": text})
    try:
        r = httpx.post(model_url(COMPAT_BASE + "/chat/completions"),
                       json={"model": model, "temperature": float(temperature),
                             "messages": messages},
                       headers={"Authorization": "Bearer " + key,
                                "Content-Type": "application/json"},
                       timeout=CHAT_TIMEOUT)
    except httpx.HTTPError as e:
        raise AiError("Model provider unavailable") from None
    if r.status_code // 100 != 2:
        raise AiError("Model provider unavailable") from None
    data = safe_json(r) or {}
    choices = data.get("choices") or []
    content = ((choices[0] or {}).get("message") or {}).get("content", "") if choices else ""
    tokens = int(((data.get("usage") or {}).get("total_tokens")) or 0)
    if not str(content).strip():
        raise AiError("模型未返回内容")
    return str(content), tokens


def user_chat(session, user, system: str, user_text: str, *, model: str = "",
              temperature: float = 0.8, title: str = "", note: str = "") -> dict:
    """用户买单调用：走 ai_proxy 钱包闭环，返回 {content, cost, total_tokens, total_balance}。"""
    from app.tools.ai_proxy.chat_service import chat_complete
    return chat_complete(session, user, model=_chat_model(model),
                         system=system, user_text=user_text, temperature=temperature,
                         title=title or "广告成片工坊 · AI", note=note)


def parse_json(raw: str) -> Any:
    """从模型输出里抠 JSON。

    大模型的 JSON 输出有几种很常见的脏法，逐一容忍（顺序从代价低到代价高）：
      1. 用 ```json 围栏包起来；
      2. JSON 前后还带一段解释性废话；
      3. 数组/对象末尾多一个逗号；
      4. **字符串里有裸换行/制表符** —— 中文长文本最常见的一种，标准 json 会直接报错，
         `strict=False` 就能解析。
    全都不成才抛 AiError，并把原文开头带上，便于在任务明细里定位到底吐了什么。
    """
    s = (raw or "").strip()
    m = _JSON_BLOCK.search(s)
    if m:
        s = m.group(1).strip()
    if not s.startswith(("{", "[")):
        start = min([i for i in (s.find("{"), s.find("[")) if i >= 0], default=-1)
        end = max(s.rfind("}"), s.rfind("]"))
        if start >= 0 and end > start:
            s = s[start:end + 1]
    candidates = (s, re.sub(r",\s*([}\]])", r"\1", s))
    for strict in (True, False):
        for candidate in candidates:
            try:
                return json.loads(candidate, strict=strict)
            except ValueError:
                continue
    raise AiError("Model provider unavailable") from None


