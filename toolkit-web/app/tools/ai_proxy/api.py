"""代理模式接口（/api/proxy/* 与 /api/wallet/*）。

安全模型：官方 DashScope Key 只在服务端读取并注入 Authorization，任何响应都不包含它；
客户端只拿 task_id / 产物直链。计费模型（仿 New API）：
  生成类：提交前按价目表「预扣」→ 轮询到 SUCCEEDED「结算」/ FAILED「退款」；
  chat 类：预扣一笔上限 hold → 同步调用完成后按实际 tokens「多退少补」结算。
用户中途关软件导致 pending 滞留：/api/wallet* 读取时惰性对账（查云侧任务终态后补结算/退款）。
"""
from __future__ import annotations
from app.core.secret_guard import model_url, safe_json


import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import settings_store as store
from app.core import wallet
from app.core.auth import get_current_user
from app.core.billing import BillingError
from app.core.config import settings
from app.core.db import User, WalletTransaction, get_session
from app.core.auth import require_admin
from app.core.sk_usage import is_banned
from app.tools.ai_proxy import image_errors, image_process, pricing, wan3

log = logging.getLogger("ai_proxy")
router = APIRouter(prefix="/api", tags=["ai-proxy"])

DASHSCOPE_BASE = "https://dashscope.aliyuncs.com/api/v1"
COMPAT_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"
SUBMIT_TIMEOUT = 60.0
POLL_TIMEOUT = 30.0
CHAT_TIMEOUT = 120.0


# 门禁与官方 Key 读取抽到 chat_service（供 /api/proxy/chat 薄壳与爆款工作台复用），此处委托保持单一来源。
from app.tools.ai_proxy.chat_service import official_key as _official_key, guard as _guard  # noqa: E402


def _enabled() -> bool:
    return store.feature_enabled("proxy_enabled")


def _billing_http(e: BillingError) -> HTTPException:
    return HTTPException(e.code, e.message)


# ---------- 云侧调用 ----------

def _submit_dashscope(path: str, body: dict, *, base: str = DASHSCOPE_BASE) -> str:
    """提交异步任务，返回 task_id；云侧拒绝 → HTTPException 502（上层退款）。"""
    headers = {"Authorization": "Bearer " + _official_key(),
               "Content-Type": "application/json", "X-DashScope-Async": "enable"}
    try:
        r = httpx.post(model_url(base + path), json=body, headers=headers, timeout=SUBMIT_TIMEOUT)
    except httpx.HTTPError as e:
        raise HTTPException(502, "Model provider unavailable") from None
    try:
        data = safe_json(r)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, "百炼提交响应解析失败") from e
    task_id = ((data.get("output") or {}).get("task_id")) if isinstance(data, dict) else ""
    if r.status_code >= 400 or not task_id:
        msg = "Model provider unavailable"
        raise HTTPException(502, "Model provider unavailable") from None
    return task_id


def _query_dashscope_task(task_ref: str, *, base: str = DASHSCOPE_BASE) -> dict:
    """查询异步任务状态：返回 output（含 task_status / 产物）；网络异常抛 502。"""
    headers = {"Authorization": "Bearer " + _official_key()}
    try:
        r = httpx.get(model_url(f"{base}/tasks/{task_ref}"), headers=headers, timeout=POLL_TIMEOUT)
        r.raise_for_status()
        data = safe_json(r)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, "Model provider unavailable") from None
    output = dict(data.get("output") or {}) if isinstance(data, dict) else {}
    if isinstance(data, dict) and isinstance(data.get("usage"), dict):
        output["_usage"] = data["usage"]
    return output


def _query_transaction(txn: WalletTransaction) -> dict:
    if txn.model == wan3.MODEL:
        return _query_dashscope_task(txn.task_ref, base=wan3.task_base(txn))
    return _query_dashscope_task(txn.task_ref)


def _extract_urls(output: dict) -> tuple[str, list[str]]:
    """从 output 提取产物：视频直链 + results[] 直链列表（兼容 video_url 与 results[]）。

    视频任务不会同时产图：video_url 缺失时客户端可回退取 image_urls[0]（万相偶发把
    视频放 results[].url，对齐桌面端 localVideoGen.firstVideoUrl 的兼容取值）。
    """
    video = output.get("video_url") if isinstance(output.get("video_url"), str) else ""
    images: list[str] = []
    for res in output.get("results") or []:
        if not isinstance(res, dict):
            continue
        if not video and isinstance(res.get("video_url"), str) and res.get("video_url"):
            video = res["video_url"]
        u = res.get("url") or res.get("image_url")
        if isinstance(u, str) and u:
            images.append(u)
    return video, images


def _finalize(session, txn: WalletTransaction, output: dict) -> str:
    """按云侧终态结算/退款；返回规整后的 task_status。非终态原样返回。"""
    st = str(output.get("task_status") or "").upper()
    if st == "SUCCEEDED":
        if txn.model == wan3.MODEL:
            final = wan3.final_cost(txn, output.get("_usage") or {})
            if final is not None:
                wallet.settle(session, txn.id, final_cost=final)
            else:
                log.warning("Wan3 succeeded without billing usage; hold pending txn=%s", txn.id)
        else:
            wallet.settle(session, txn.id)
    elif st == "UNKNOWN" and txn.model == wan3.MODEL:
        # Wan3 task IDs expire after 24h. Expiry does not prove generation failed.
        log.warning("Wan3 task expired or unknown; billing requires reconciliation txn=%s", txn.id)
    elif st in ("FAILED", "CANCELED", "UNKNOWN"):
        res0 = (output.get("results") or [{}])[0] if output.get("results") else {}
        reason = " ".join(filter(None, [
            str(output.get("code") or (res0.get("code") if isinstance(res0, dict) else "") or ""),
            str(output.get("message") or (res0.get("message") if isinstance(res0, dict) else "") or st)]))
        wallet.refund(session, txn.id, reason=reason[:200])
    return st


def _reconcile_stale(session, user: User) -> None:
    """惰性对账：用户关了软件没轮询到终态的 pending，读账单/状态时补一刀。容错静默。"""
    for txn in wallet.stale_pendings(session, user.id):
        if txn.biz == "video-insight":
            continue  # Durable video worker owns these internal stage references.
        try:
            if txn.biz == "chat" or not txn.task_ref:
                # chat 是同步结算，滞留说明服务中断在半路——按失败退款
                wallet.refund(session, txn.id, reason="服务中断，自动退回")
                continue
            _finalize(session, txn, _query_transaction(txn))
        except Exception:  # noqa: BLE001
            log.warning("对账失败 txn=%s task=%s", txn.id, txn.task_ref, exc_info=True)


# ---------- 状态 / 钱包 ----------

@router.get("/proxy/status")
def proxy_status(user: User = Depends(get_current_user)):
    """代理模式总览：开关、价目表、当前余额。桌面端设置页/模式提示条用。"""
    with get_session() as s:
        u = s.get(User, user.id)
        return {
            "enabled": _enabled(),
            "key_configured": bool(store.get_str("builtin_dashscope_key", settings.builtin_dashscope_key)),
            "balance": round(u.balance, 2),
            "commission_balance": round(u.commission_balance, 2),
            "total_balance": wallet.total_balance(u),
            "prices": pricing.public_price_table(),   # 只含 unit/price，不下发成本等运营信息
        }


@router.get("/wallet")
def wallet_overview(user: User = Depends(get_current_user)):
    """余额总览（惰性对账后）：个人中心凸显余额用。"""
    with get_session() as s:
        _reconcile_stale(s, user)
        u = s.get(User, user.id)
        return {"balance": round(u.balance, 2),
                "commission_balance": round(u.commission_balance, 2),
                "total_balance": wallet.total_balance(u)}


@router.get("/wallet/transactions")
def wallet_transactions(limit: int = 20, offset: int = 0, user: User = Depends(get_current_user)):
    """逐笔账单（新→旧）：什么项目、扣了多少、结算状态、扣完剩多少。"""
    with get_session() as s:
        _reconcile_stale(s, user)
        data = wallet.list_transactions(s, user.id, limit, offset)
        for row in data["rows"]:
            if row["model"] == wan3.MODEL:
                row["note"] = wan3.display_note(row["note"])
        u = s.get(User, user.id)
        data["balance"] = round(u.balance, 2)
        data["commission_balance"] = round(u.commission_balance, 2)
        data["total_balance"] = wallet.total_balance(u)
        return data


def _clean_params(raw_p: dict) -> dict:
    """parameters 白名单 + 夹紧：只认 size / n。

    ⚠️ 不转发 duration：万相2.x 视频模型固定输出时长、不支持自定义 duration，
    传了会报「duration customization is not supported」。时长由 pricing 的 secs 固定计费。
    """
    params: dict = {}
    raw_p = raw_p or {}
    if isinstance(raw_p.get("size"), str) and raw_p["size"].strip():
        params["size"] = raw_p["size"].strip()[:20]
    try:
        n = int(raw_p.get("n"))
        params["n"] = min(max(n, 1), 4)
    except (TypeError, ValueError):
        pass
    return params


# ---------- 扣费前报价（客户端确认框的权威数据源） ----------

class QuoteIn(BaseModel):
    kind: str                    # t2v / i2v / t2i / imageedit / imgproc / video_extend / chat / asr / vl-prompt / vl-image / voice_enroll / tts
    model: str = ""
    parameters: dict = {}        # 生成类：size / duration / n
    count: int = 1               # 批量条数（预估合计用；实际仍逐条提交逐条扣）
    chars: int = 0               # tts 专用：文案字符数（按字符计费的报价依据）


@router.post("/proxy/quote")
def proxy_quote(body: QuoteIn, user: User = Depends(get_current_user)):
    """报价：本次（或批量 N 次）预计扣多少。客户端必须先展示此金额、用户确认后再提交。

    chat 类返回的是预扣上限（is_hold=True，按实际用量结算、只退不补扣超出部分）。
    """
    model = (body.model or "").strip()
    if body.kind == "imgproc":
        model = model or image_process.MODEL   # 产品图处理固定模型，客户端可不传
    count = min(max(int(body.count or 1), 1), 50)
    try:
        if body.kind == "chat":
            cost, _ = pricing.estimate_chat_hold(model)
            title, is_hold = f"AI 文案 · {model}", True
        elif body.kind == "asr":
            cost, _ph, _mn = pricing.estimate_asr()
            title, is_hold = "视频转文本", True   # 预扣上限，按识别时长结算
        elif body.kind == "vl-prompt":
            cost, _ = pricing.estimate_vl_hold(model or "qwen-vl-max")
            title, is_hold = "视频反推提示词", True
        elif body.kind == "vl-image":
            cost, _ = pricing.estimate_vl_hold(model or "qwen-vl-max",
                                               ktokens=pricing.VL_IMAGE_HOLD_KTOKENS)
            title, is_hold = "看图写文案", True
        elif body.kind == "voice_enroll":
            cost = pricing.estimate_enroll()
            title, is_hold = "声音复刻", False
        elif body.kind == "tts":
            cost = pricing.estimate_tts(max(int(body.chars or 1), 1))
            title, is_hold = "配音 · TTS", False
        elif body.kind == "wan3":
            cost, title = pricing.estimate_gen(body.kind, model, body.parameters)
            is_hold = True
        else:
            cost, title = pricing.estimate_gen(body.kind, model, _clean_params(body.parameters))
            is_hold = False
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    total = pricing.yuan_ceil(cost * count)
    with get_session() as s:
        u = s.get(User, user.id)
        bal = wallet.total_balance(u)
    return {"kind": body.kind, "model": model, "title": title,
            "cost": cost, "count": count, "total": total, "is_hold": is_hold,
            "total_balance": bal, "enough": bal >= total,
            "enabled": _enabled(),
            "key_configured": bool(store.get_str("builtin_dashscope_key", settings.builtin_dashscope_key))}


@router.get("/proxy/image-process/functions")
def proxy_image_process_functions(user: User = Depends(get_current_user)):
    """产品图处理支持的 function 目录（服务端为准）：前端下拉以此校验，避免与云侧取值漂移。"""
    return {"model": image_process.MODEL, "functions": image_process.list_functions()}


# ---------- 管理员：代理价格配置表（后台『代理价格』页） ----------

@router.get("/admin/proxy-prices")
def admin_proxy_prices(admin: User = Depends(require_admin)):
    """按功能分组的完整价目（含成本底线），供后台表格直观展示与编辑。"""
    table = pricing.price_table()
    rows = [{"model": k, "group": v["group"], "label": v["label"], "unit": v["unit"],
             "price": v["price"], "cost": v["cost"], "default_price": pricing.DEFAULT_PRICES[k]["price"]}
            for k, v in table.items()]
    return {"rows": rows, "enabled": _enabled()}


class ProxyPricesIn(BaseModel):
    prices: dict = {}   # {model_id: 新售价}


@router.put("/admin/proxy-prices")
def admin_proxy_prices_update(body: ProxyPricesIn, admin: User = Depends(require_admin)):
    """批量改售价 → 写 setting.proxy_price_json，即时生效。

    成本底线（不搭钱红线）：任何一项低于 cost 整单拒绝，并逐项指明差多少。
    """
    table = pricing.DEFAULT_PRICES
    cleaned: dict[str, float] = {}
    bad: list[str] = []
    for k, v in (body.prices or {}).items():
        if k not in table:
            continue
        try:
            price = round(float(v), 4)
        except (TypeError, ValueError):
            bad.append(f"{k}：不是有效数字")
            continue
        cost = table[k]["cost"]
        if price < cost:
            bad.append(f"{k}：售价 ¥{price} 低于成本底线 ¥{cost}（{table[k]['group']} · {table[k]['label']}）")
            continue
        cleaned[k] = price
    if bad:
        raise HTTPException(400, "以下售价低于成本底线，已拒绝保存（平台中转不能搭钱）：\n" + "\n".join(bad))
    import json as _json
    store.set_value("proxy_price_json", _json.dumps(cleaned, ensure_ascii=False))
    return {"ok": True, "saved": len(cleaned)}


# ---------- 生成类代理（万相异步任务） ----------

class GenSubmitIn(BaseModel):
    kind: str                    # t2v / i2v / t2i / imageedit / imgproc / video_extend
    model: str = ""
    input: dict = {}             # 按 kind 白名单过滤（prompt / img_url / base_image_url …）
    parameters: dict = {}        # 只认 size / duration / n
    note: str = ""               # 账单备注（提示词摘要）


@router.post("/proxy/gen/submit")
def proxy_gen_submit(body: GenSubmitIn, user: User = Depends(get_current_user)):
    """官方 Key 提交生成任务：报价 → 预扣 → 转发提交 → 回填 task_id。

    提交失败当场全额退款，不让用户的钱悬着。
    """
    kind_cfg = pricing.KINDS.get(body.kind)
    if not kind_cfg:
        raise HTTPException(400, f"未知调用类型：{body.kind}")

    model = (body.model or "").strip()
    wan3_note = ""
    if body.kind == "wan3":
        try:
            inp, params = wan3.build_payload(body.input or {}, body.parameters or {})
            wan3_note = wan3.snapshot(params, has_video=wan3.has_video(inp), note=body.note)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    elif body.kind == "imgproc":
        # 产品图处理：10 种 function 各有各的生效参数，规整/校验/prompt 兜底交给 image_process。
        model = model or image_process.MODEL
        try:
            inp, params = image_process.build_payload(body.input or {}, body.parameters or {})
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    else:
        # 入参白名单：input 只保留该 kind 允许的字段，parameters 只认 size/duration/n（并夹紧）
        inp = {k: v for k, v in (body.input or {}).items()
               if k in kind_cfg["input_keys"] and isinstance(v, str) and v.strip()}
        params = _clean_params(body.parameters)
    try:
        cost, title = pricing.estimate_gen(body.kind, model,
            {**params, "has_reference_video": wan3.has_video(inp)} if body.kind == "wan3" else params)
        if wan3_note:
            cost = wan3.snapshot_amount(wan3_note)
            max_cost = body.parameters.get("max_cost")
            if max_cost is not None:
                import math
                if type(max_cost) not in (int, float) or not math.isfinite(max_cost) or cost > max_cost + 1e-9:
                    raise ValueError("Wan 3.0 报价已变化，请重新获取费用并确认后提交")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if body.kind == "imgproc":
        title = f"{title} · {image_process.func_cfg(inp['function'])['label']}"   # 账单里看得出用了哪种处理

    with get_session() as s:
        _guard(s, user)
        _official_key()   # 未配置官方 Key 时先 503，不进扣费
        try:
            txn = wallet.pre_consume(s, user.id, biz=body.kind, model=model, title=title,
                                     amount=cost, note=wan3_note or (body.note or "")[:200])
        except BillingError as e:
            raise _billing_http(e) from e
        try:
            payload = {"model": model, "input": inp, "parameters": params}
            task_id = (_submit_dashscope(kind_cfg["path"], payload, base=wan3.task_base(txn))
                       if wan3_note else _submit_dashscope(kind_cfg["path"], payload))
        except HTTPException as e:
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            if body.kind in {"imageedit", "imgproc"}:
                raise HTTPException(e.status_code, image_errors.explain(str(e.detail))) from e
            raise
        wallet.bind_task(s, txn.id, task_id)
        u = s.get(User, user.id)
        return {"task_id": task_id, "cost": cost, "title": title,
                "total_balance": wallet.total_balance(u)}


@router.get("/proxy/gen/tasks/{task_ref}")
def proxy_gen_task(task_ref: str, user: User = Depends(get_current_user)):
    """轮询任务：终态即自动结算/退款。只允许查自己的任务。"""
    from sqlmodel import select
    with get_session() as s:
        txn = s.exec(select(WalletTransaction).where(
            WalletTransaction.task_ref == task_ref,
            WalletTransaction.user_id == user.id)).first()
        if not txn:
            raise HTTPException(404, "任务不存在")
        output = _query_transaction(txn)
        st = _finalize(s, txn, output)
        video, images = _extract_urls(output)
        s.refresh(txn)
        u = s.get(User, user.id)
        return {"task_status": st or "PENDING",
                "video_url": video, "image_urls": images,
                "message": ("云端任务记录已过期或暂不可查，费用仍待核对，请联系管理员；这不代表生成失败或已退款"
                            if txn.model == wan3.MODEL and st == "UNKNOWN" else
                            image_errors.output_message(output) if txn.biz in {"imageedit", "imgproc"} else str(output.get("message") or "")),
                "billing_status": txn.status, "cost": txn.amount, "final_cost": txn.final_cost,
                "total_balance": wallet.total_balance(u)}


# ---------- chat 代理（通义千问，OpenAI 兼容，非流式） ----------

class ChatIn(BaseModel):
    model: str = ""
    system: str = ""
    user: str = ""
    temperature: float = 0.8
    note: str = ""               # 账单备注（用途摘要，如「标题话题」）


@router.post("/proxy/chat")
def proxy_chat(body: ChatIn, user: User = Depends(get_current_user)):
    """官方 Key 代理 chat（薄壳）：内核抽到 chat_service.chat_complete 供多处复用，行为不变。"""
    from app.tools.ai_proxy.chat_service import chat_complete
    with get_session() as s:
        return chat_complete(s, user, model=body.model, system=body.system, user_text=body.user,
                             temperature=body.temperature, note=body.note)


# ---------- 视频转文本代理（DashScope 录音文件识别，服务端异步 ASR，按时长计费） ----------

ASR_SUBMIT_PATH = "/services/audio/asr/transcription"
ASR_MODELS = {"fun-asr", "paraformer-v2", "paraformer-v1"}   # 允许的 ASR 模型白名单
VL_MODELS = {"qwen-vl-max", "qwen-vl-plus"}                  # 允许的视觉模型白名单
ASR_POLL_TIMEOUT = 600      # 整体轮询超时（秒）
ASR_POLL_INTERVAL = 3.0


def _dashscope_asr(file_url: str, model: str, hints: list[str]) -> tuple[str, float]:
    """Legacy text/duration projection; endpoint retains its existing billing wrapper."""
    from .provider_service import transcribe, ProviderError
    try:
        result = transcribe(file_url, model=model, hints=hints)
    except ProviderError as exc:
        messages = {
            "media_read_failed": "百炼无法下载素材，请重新解析链接；若仍失败，请管理员检查素材公网地址是否可访问",
            "unsupported_input": "素材音频格式不受支持或文件损坏，请更换视频后重试",
            "no_speech": "未识别到有效语音，无法提取口播文案，请尝试有清晰人声的视频",
            "authentication": "官方语音识别 Key 无效或无权限，请联系管理员检查百炼配置",
            "not_configured": "尚未配置官方语音识别 Key，请联系管理员",
            "timeout": "语音识别超时，请稍后重试",
            "transport_error": "无法连接语音识别服务，请稍后重试",
            "missing_transcript": "语音识别服务未返回转写结果，请稍后重试",
            "invalid_transcription_url": "语音识别服务返回的结果地址无效，请联系管理员",
        }
        detail = messages.get(exc.code, "语音识别服务处理失败，请稍后重试或联系管理员")
        detail += f"（{exc.code}）"
        if exc.provider_task_id:
            detail += f"；任务编号：{exc.provider_task_id}"
        raise HTTPException(504 if exc.code == "timeout" else 502, detail) from None
    return result.payload["text"], result.payload["duration_ms"] / 1000.0


def _fetch_transcript(out: dict) -> tuple[str, float]:
    """从 ASR 结果拉取 transcription_url JSON，拼文本 + 取音频时长（秒）。"""
    texts: list[str] = []
    dur_ms = 0
    for res in out.get("results") or []:
        turl = res.get("transcription_url") if isinstance(res, dict) else ""
        if not turl:
            continue
        try:
            jd = httpx.get(turl, timeout=POLL_TIMEOUT).json()
        except Exception:  # noqa: BLE001
            continue
        for t in jd.get("transcripts") or []:
            if t.get("text"):
                texts.append(t["text"])
            dur_ms = max(dur_ms, int(t.get("content_duration_in_milliseconds") or 0))
        props = jd.get("properties") or {}
        dur_ms = max(dur_ms, int(props.get("original_duration_in_milliseconds") or 0))
    return "".join(texts).strip(), dur_ms / 1000.0


class AsrIn(BaseModel):
    file_url: str                       # 素材公网直链（先经 /api/video-rewrite/*ephemeral* 拿到）
    model: str = "fun-asr"
    language_hints: list[str] = []
    note: str = ""


@router.post("/proxy/asr")
def proxy_asr(body: AsrIn, user: User = Depends(get_current_user)):
    """官方 Key 代理「视频转文本」：预扣 → 服务端 ASR → 按实际时长结算（多退少补）。"""
    model = (body.model or "fun-asr").strip()
    if model not in ASR_MODELS:
        raise HTTPException(400, f"不支持的语音识别模型：{model}")
    if not (body.file_url or "").strip():
        raise HTTPException(400, "缺少素材直链")
    hold, per_hour, _min = pricing.estimate_asr()

    with get_session() as s:
        _guard(s, user)
        _official_key()
        try:
            txn = wallet.pre_consume(s, user.id, biz="asr", model=model, title="视频转文本",
                                     amount=hold, note=(body.note or "")[:200])
        except BillingError as e:
            raise _billing_http(e) from e
        try:
            text, dur = _dashscope_asr(body.file_url.strip(), model,
                                       [h for h in (body.language_hints or []) if isinstance(h, str)][:4])
        except HTTPException as e:
            wallet.refund(s, txn.id, reason=str(e.detail)[:200])
            raise
        except Exception as e:  # noqa: BLE001
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "语音识别失败，费用已退回") from e
        if not text:
            wallet.refund(s, txn.id, reason="未识别到文本")
            u = s.get(User, user.id)
            return {"text": "", "cost": 0.0, "duration": dur, "total_balance": wallet.total_balance(u)}
        final = pricing.settle_asr_cost(per_hour, dur)
        wallet.settle(s, txn.id, final_cost=final)
        u = s.get(User, user.id)
        return {"text": text, "cost": final, "duration": round(dur, 1),
                "total_balance": wallet.total_balance(u)}


# ---------- 视频反推提示词代理（qwen-vl 多模态，看视频反推，按 token 计费） ----------

class VlPromptIn(BaseModel):
    file_url: str = ""           # 视频直链 → 视频反推提示词
    image_url: str = ""          # 图片直链 → 看图写文案（产品图卖点/描述）。与 file_url 二选一，图优先
    model: str = "qwen-vl-max"
    system: str = ""
    user: str = ""
    note: str = ""


@router.post("/proxy/vl-prompt")
def proxy_vl_prompt(body: VlPromptIn, user: User = Depends(get_current_user)):
    """官方 Key 代理 qwen-vl：预扣 hold → 服务端调用 → 按 tokens 结算（多退少补）。

    传 image_url 走「看图写文案」（产品图描述/卖点，预扣更小），传 file_url 走「视频反推提示词」。
    """
    model = (body.model or "qwen-vl-max").strip()
    if model not in VL_MODELS:
        raise HTTPException(400, f"不支持的视觉模型：{model}")
    src = (body.image_url or "").strip()
    is_image = bool(src)
    if not is_image:
        src = (body.file_url or "").strip()
    if not src:
        raise HTTPException(400, "缺少图片或视频直链")
    title = "看图写文案" if is_image else "视频反推提示词"
    try:
        hold, unit_price = pricing.estimate_vl_hold(
            model, ktokens=pricing.VL_IMAGE_HOLD_KTOKENS if is_image else pricing.VL_HOLD_KTOKENS)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e

    with get_session() as s:
        _guard(s, user)
        _official_key()
        try:
            txn = wallet.pre_consume(s, user.id, biz="vl", model=model, title=title,
                                     amount=hold, note=(body.note or "")[:200])
        except BillingError as e:
            raise _billing_http(e) from e

        messages = []
        if str(body.system or "").strip():
            messages.append({"role": "system", "content": str(body.system).strip()})
        media = ({"type": "image_url", "image_url": {"url": src}} if is_image
                 else {"type": "video_url", "video_url": {"url": src}})
        default_ask = "请根据这张图片写出产品描述。" if is_image else "请反推这段视频的生成提示词。"
        messages.append({"role": "user", "content": [
            media,
            {"type": "text", "text": str(body.user or default_ask)},
        ]})
        try:
            r = httpx.post(model_url(COMPAT_BASE + "/chat/completions"),
                           json={"model": model, "messages": messages},
                           headers={"Authorization": "Bearer " + _official_key(),
                                    "Content-Type": "application/json"},
                           timeout=CHAT_TIMEOUT)
            data = safe_json(r)
            content = (data["choices"][0]["message"]["content"] or "").strip()
        except Exception as e:  # noqa: BLE001
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "模型调用失败，费用已退回，请稍后重试") from e
        if r.status_code >= 400 or not content:
            msg = "Model provider unavailable"
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "Model provider unavailable") from None
        usage = data.get("usage") or {}
        ktokens = (float(usage.get("total_tokens") or 0)) / 1000.0
        final = min(max(pricing.yuan_ceil(ktokens * unit_price), 0.05), hold) if ktokens > 0 else txn.amount
        wallet.settle(s, txn.id, final_cost=final)
        u = s.get(User, user.id)
        return {"content": content, "cost": final,
                "total_tokens": int(usage.get("total_tokens") or 0),
                "total_balance": wallet.total_balance(u)}


# ---------- 数字人合成代理（声音复刻 / 配音 TTS / 对口型 videoretalk） ----------

TTS_PATH = "/services/audio/tts/SpeechSynthesizer"
ENROLL_PATH = "/services/audio/tts/customization"
RETALK_PATH = "/services/aigc/image2video/video-synthesis"


def _probe_url_seconds(url: str) -> float:
    """ffprobe 直接探测远程直链时长（秒）；失败返回 0。用于对口型按输出时长计费。"""
    import subprocess
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", url],
            capture_output=True, text=True, timeout=60)
        return float((out.stdout or "0").strip() or 0)
    except Exception:  # noqa: BLE001
        return 0.0


class EnrollIn(BaseModel):
    sample_url: str
    target_model: str = "cosyvoice-v3.5-flash"
    prefix: str = "xiats"


@router.post("/proxy/voice-enroll")
def proxy_voice_enroll(body: EnrollIn, user: User = Depends(get_current_user)):
    """官方 Key 代理「声音复刻」：固定收费预扣 → 复刻 → 成功结算 / 失败退回。返回 voice_id。"""
    if not settings.synth_enabled:
        raise HTTPException(503, "语音合成已关闭")
    if not (body.sample_url or "").strip():
        raise HTTPException(400, "缺少声音样本直链")
    cost = pricing.estimate_enroll()
    with get_session() as s:
        _guard(s, user)
        key = _official_key()
        try:
            txn = wallet.pre_consume(s, user.id, biz="voice_enroll", model=body.target_model,
                                     title="声音复刻", amount=cost)
        except BillingError as e:
            raise _billing_http(e) from e
        try:
            r = httpx.post(model_url(DASHSCOPE_BASE + ENROLL_PATH), timeout=CHAT_TIMEOUT,
                           headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
                           json={"model": "voice-enrollment", "input": {
                               "action": "create_voice", "target_model": body.target_model,
                               "prefix": (body.prefix or "xiats"), "url": body.sample_url.strip()}})
            data = safe_json(r)
            voice_id = ((data.get("output") or {}).get("voice_id")) or data.get("voice_id")
        except Exception as e:  # noqa: BLE001
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "声音复刻失败，费用已退回") from e
        if r.status_code >= 400 or not voice_id:
            msg = "Model provider unavailable"
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "Model provider unavailable") from None
        wallet.settle(s, txn.id)
        u = s.get(User, user.id)
        return {"voice_id": voice_id, "cost": cost, "total_balance": wallet.total_balance(u)}


class TtsIn(BaseModel):
    text: str
    voice: str
    model: str = "cosyvoice-v3.5-flash"
    format: str = "wav"
    sample_rate: int = 24000


# Qwen-TTS 走多模态生成端点（与 CosyVoice 的 SpeechSynthesizer 不是同一条），
# 且发音人是云侧固定的 7 个预置名，不需要复刻。
QWEN_TTS_PATH = "/services/aigc/multimodal-generation/generation"
QWEN_TTS_MODELS = {"qwen-tts", "qwen-tts-latest"}
# 2026-08-03 实测的权威清单——云侧在拒绝无效音色时会把它原样吐出来。
QWEN_TTS_VOICES = {"Cherry", "Serena", "Ethan", "Chelsie", "Dylan", "Jada", "Sunny"}


def _tts_call(model: str, text: str, voice: str, fmt: str, sample_rate: int) -> tuple[int, dict, str]:
    """按模型分发到对应的云侧端点。返回 (status, 原始响应, 音频直链)。"""
    if not settings.synth_enabled:
        raise HTTPException(503, "语音合成已关闭")
    key = _official_key()
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if model in QWEN_TTS_MODELS:
        r = httpx.post(model_url(DASHSCOPE_BASE + QWEN_TTS_PATH), timeout=CHAT_TIMEOUT, headers=headers,
                       json={"model": model, "input": {"text": text, "voice": voice}})
    else:
        r = httpx.post(model_url(DASHSCOPE_BASE + TTS_PATH), timeout=CHAT_TIMEOUT, headers=headers,
                       json={"model": model, "input": {
                           "text": text, "voice": voice,
                           "format": fmt, "sample_rate": sample_rate}})
    try:
        data = safe_json(r)
    except ValueError:
        return r.status_code, {}, ""
    return r.status_code, data, (((data.get("output") or {}).get("audio") or {}).get("url") or "")


@router.post("/proxy/tts")
def proxy_tts(body: TtsIn, user: User = Depends(get_current_user)):
    """官方 Key 代理「配音 TTS」：按字符数计费。返回音频直链。

    两条链路同一个入口、同一个「元/万字」售价，只有 cost 底线不同（见 pricing.TTS_PRICE_KEY）：
      · cosyvoice-v3.5-flash —— 用户自己复刻的音色，voice 是 voice_id
      · qwen-tts / qwen-tts-latest —— 系统音色，voice 是 7 个预置发音人之一
    """
    if not settings.synth_enabled:
        raise HTTPException(503, "语音合成已关闭")
    text = (body.text or "").strip()
    if not text:
        raise HTTPException(400, "文案为空")
    if len(text) > 20000:
        raise HTTPException(413, "文案过长")
    voice = (body.voice or "").strip()
    if not voice:
        raise HTTPException(400, "缺少音色")
    model = (body.model or "cosyvoice-v3.5-flash").strip()
    # 预置发音人拼错会让云侧回 400 且已经预扣过，不如在这里挡掉
    if model in QWEN_TTS_MODELS and voice not in QWEN_TTS_VOICES:
        raise HTTPException(400, f"不支持的系统音色：{voice}"
                                 f"（可选 {'/'.join(sorted(QWEN_TTS_VOICES))}）")
    cost = pricing.estimate_tts(len(text), model)
    with get_session() as s:
        _guard(s, user)
        _official_key()
        title = "配音 · 系统音色" if model in QWEN_TTS_MODELS else "配音 · TTS"
        try:
            txn = wallet.pre_consume(s, user.id, biz="tts", model=model, title=title,
                                     amount=cost, note=text[:60])
        except BillingError as e:
            raise _billing_http(e) from e
        try:
            status, data, audio_url = _tts_call(
                model, text, voice, body.format or "wav", int(body.sample_rate or 24000))
        except Exception as e:  # noqa: BLE001
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "配音失败，费用已退回") from e
        if status >= 400 or not audio_url:
            msg = "Model provider unavailable"
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise HTTPException(502, "Model provider unavailable") from None
        wallet.settle(s, txn.id)
        u = s.get(User, user.id)
        return {"audio_url": audio_url, "format": body.format or "wav",
                "cost": cost, "total_balance": wallet.total_balance(u)}


class RetalkIn(BaseModel):
    video_url: str
    audio_url: str
    model: str = "videoretalk"
    video_extension: bool = True


@router.post("/proxy/retalk/submit")
def proxy_retalk_submit(body: RetalkIn, user: User = Depends(get_current_user)):
    """官方 Key 代理「对口型」：服务端探测输出时长(=max(视频,音频))→ 预扣 → 提交异步任务。

    时长探测失败则拒绝（不瞎收费也不亏本）；轮询到终态由 /proxy/retalk/task 结算/退款。
    """
    if not (body.video_url or "").strip() or not (body.audio_url or "").strip():
        raise HTTPException(400, "缺少出镜视频或音频直链")
    dur = max(_probe_url_seconds(body.video_url.strip()), _probe_url_seconds(body.audio_url.strip()))
    if dur <= 0:
        raise HTTPException(422, "无法确定成片时长（素材直链探测失败），请稍后重试")
    cost = pricing.estimate_retalk(dur)
    with get_session() as s:
        _guard(s, user)
        _official_key()
        try:
            txn = wallet.pre_consume(s, user.id, biz="retalk", model=body.model,
                                     title=f"对口型合成 · {int(round(dur))}秒", amount=cost)
        except BillingError as e:
            raise _billing_http(e) from e
        try:
            task_id = _submit_dashscope(RETALK_PATH, {
                "model": body.model or "videoretalk",
                "input": {"video_url": body.video_url.strip(), "audio_url": body.audio_url.strip()},
                "parameters": {"video_extension": bool(body.video_extension)}})
        except HTTPException as e:
            wallet.refund(s, txn.id, reason="Model provider unavailable")
            raise
        wallet.bind_task(s, txn.id, task_id)
        u = s.get(User, user.id)
        return {"task_id": task_id, "cost": cost, "duration": round(dur, 1),
                "total_balance": wallet.total_balance(u)}


@router.get("/proxy/retalk/task/{task_ref}")
def proxy_retalk_task(task_ref: str, user: User = Depends(get_current_user)):
    """轮询对口型任务：终态即自动结算/退款。只允许查自己的任务。"""
    from sqlmodel import select
    with get_session() as s:
        txn = s.exec(select(WalletTransaction).where(
            WalletTransaction.task_ref == task_ref,
            WalletTransaction.user_id == user.id)).first()
        if not txn:
            raise HTTPException(404, "任务不存在")
        output = _query_dashscope_task(task_ref)
        st = _finalize(s, txn, output)
        video, images = _extract_urls(output)
        s.refresh(txn)
        u = s.get(User, user.id)
        return {"task_status": st or "PENDING", "video_url": video or (images[0] if images else ""),
                "message": str(output.get("message") or ""),
                "billing_status": txn.status, "cost": txn.amount, "final_cost": txn.final_cost,
                "total_balance": wallet.total_balance(u)}
