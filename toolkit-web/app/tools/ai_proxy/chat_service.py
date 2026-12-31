"""chat 计费调用内核（从 api.py::proxy_chat 抽出的可复用服务函数，对外行为不变）。

「估价预扣 → OpenAI 兼容端点调用 → 按实际 tokens 结算（多退少补）/ 失败退款」的完整闭环：
/api/proxy/chat 薄壳与爆款工作台（content_workbench）等服务端组装 Prompt 的场景共用本入口，
避免 HTTP 自调用。官方 Key 只在服务端注入，返回值不含 Key。
"""
from __future__ import annotations
from app.core.secret_guard import model_url, safe_json


import httpx
from fastapi import HTTPException

from app.core import settings_store as store
from app.core import wallet
from app.core.billing import BillingError
from app.core.config import settings
from app.core.db import User
from app.core.sk_usage import is_banned
from app.tools.ai_proxy import pricing

COMPAT_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
CHAT_TIMEOUT = 120.0


def official_key() -> str:
    if not store.feature_enabled("proxy_enabled"):
        raise HTTPException(503, "平台代理已关闭")
    key = store.get_str("builtin_dashscope_key", settings.builtin_dashscope_key)
    if not key:
        raise HTTPException(503, "官方 Key 未配置（管理员需在后台『系统设置 → AI 能力』填写内置百炼 Key）")
    return key


def guard(session, user: User) -> None:
    """代理模式门禁：功能开关 + SK 风控黑名单（烧的是平台 Key，复用同一套限制）。"""
    if not store.feature_enabled("proxy_enabled"):
        raise HTTPException(503, "代理模式暂未开放，请切换为自己的 Key（CYOK）使用")
    if not user.is_admin and is_banned(session, user.id):
        raise HTTPException(403, "该账号已被限制使用平台 AI 能力，请联系客服")


def billing_http(e: BillingError) -> HTTPException:
    return HTTPException(e.code, e.message)


def chat_complete(session, user: User, *, model: str, system: str = "", user_text: str = "",
                  temperature: float = 0.8, note: str = "", title: str = "") -> dict:
    """官方 Key 代理 chat：预扣 hold → 同步调用 → 按实际 tokens 结算（多退少补）。

    返回 {content, cost, total_tokens, total_balance}；错误语义与原 /api/proxy/chat 一致：
    400 参数/模型无效、402 余额不足（BillingError 转出）、413 过长、502 调用失败（已退款）。
    """
    model = (model or "").strip()
    text = str(user_text or "")
    if not text.strip():
        raise HTTPException(400, "内容不能为空")
    if len(text) > 30000 or len(str(system or "")) > 10000:
        raise HTTPException(413, "内容过长")
    try:
        hold, unit_price = pricing.estimate_chat_hold(model)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e

    guard(session, user)
    official_key()
    try:
        txn = wallet.pre_consume(session, user.id, biz="chat", model=model,
                                 title=(title or f"AI 文案 · {model}"),
                                 amount=hold, note=(note or "")[:200])
    except BillingError as e:
        raise billing_http(e) from e

    messages = []
    if str(system or "").strip():
        messages.append({"role": "system", "content": str(system).strip()})
    messages.append({"role": "user", "content": text})
    temperature = min(max(float(temperature or 0.8), 0.0), 2.0)
    try:
        r = httpx.post(model_url(COMPAT_BASE + "/chat/completions"),
                       json={"model": model, "temperature": temperature, "messages": messages},
                       headers={"Authorization": "Bearer " + official_key(),
                                "Content-Type": "application/json"},
                       timeout=CHAT_TIMEOUT)
        data = safe_json(r)
        content = (data["choices"][0]["message"]["content"] or "").strip()
    except Exception as e:  # noqa: BLE001
        wallet.refund(session, txn.id, reason="Model provider unavailable")
        raise HTTPException(502, "模型调用失败，费用已退回，请稍后重试") from e
    if r.status_code >= 400 or not content:
        msg = "Model provider unavailable"
        wallet.refund(session, txn.id, reason="Model provider unavailable")
        raise HTTPException(502, "Model provider unavailable") from None

    usage = data.get("usage") or {}
    ktokens = (float(usage.get("total_tokens") or 0)) / 1000.0
    # 「可多扣不少扣」：按量结算向上取整到分（下限 1 分），封顶不超过已向用户明示的预扣额；
    # 云侧没回 usage 就按预扣额全额结算（宁可多收，不猜少收）。
    final = min(max(pricing.yuan_ceil(ktokens * unit_price), 0.01), hold) if ktokens > 0 else txn.amount
    wallet.settle(session, txn.id, final_cost=final)
    u = session.get(User, user.id)
    return {"content": content, "cost": final,
            "total_tokens": int(usage.get("total_tokens") or 0),
            "total_balance": wallet.total_balance(u)}


def allowed_chat_models() -> list[str]:
    """代理价目表内可用于工作台文案生成的 chat 模型（千 tokens 计价、排除 vl 视觉模型）。"""
    return [k for k, v in pricing.price_table().items()
            if v.get("unit") == "千tokens" and "vl" not in k]
