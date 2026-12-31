"""FastAPI 入口：认证 + 余额/充值/使用记录 + 视频号导出。

导出为同步下载（此通道多为明文 mp4）。异步任务队列/限流为后续任务。
"""
from __future__ import annotations

import re
from pathlib import Path

import asyncio
import logging
import time
import secrets

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlmodel import select
from sqlalchemy import func, and_, or_, false as sql_false
from sqlalchemy.exc import OperationalError, InterfaceError

from typing import Optional
from datetime import datetime

from app.core.config import settings
from app.core.i18n import (LocaleMiddleware, translate, translate_detail,
                           translate_metadata, public_content, display_name)
from starlette.exceptions import HTTPException as StarletteHTTPException
from app.core.db import (User, RechargeRecord, UsageRecord, CommissionRecord, PayOrder,
                         Plan, Entitlement, MembershipRecord, ApiKey, PlatformCookie, CollectTask,
                         Feedback, AppContent, AppVersion, RedemptionCode, RedemptionBatch,
                         UserLockLog,
                         get_session, init_db, gen_referral_code, gen_redemption_code,
                         get_plan, COMMISSION_RATE)
from app.core import oss as oss_mod
from app.core import public_store
from app.core import billing
from app.core import free_download as _free_download
from app.core import guest as guest_store
from app.core import settings_store as store
from app.core import ops as ops_mod
from app.core import devtools as devtools_mod
from app.core import user_lock
from app.core import scheduler
from app.core import crypto
from app.core.settings_defs import SETTING_DEFS, DEF_BY_KEY, GROUP_ORDER, GROUP_META
from app.payment import hupijiao
from app.tools import registry
from app import openapi_skill
from app.core.auth import (hash_password, verify_password, gen_api_credentials,
                           get_current_user, get_current_user_optional, require_admin,
                           get_api_user, require_openapi_user, require_openapi_apiuser,
                           get_client)
from app.core import session_store
from app.resolve.resolver import CookieExpired, ResolveError
from app.pipeline.exporter import export, export_id_to_name
from app.tools.video_rewrite.api import router as video_rewrite_router
from app.tools.video_upscale.api import router as video_upscale_router
from app.tools.ai_proxy.api import router as ai_proxy_router
from app.tools.gen_history.api import router as gen_history_router
from app.tools.video_insight.api import router as video_insight_router
from app.tools.voice_library.api import router as voice_library_router
from app.tools.digital_human.api import router as digital_human_router
from app.tools.digital_human.compose import router as digital_human_compose_router
from app import openapi_skill
from app.tools.llm_gateway.api import router as llm_gateway_router
from app.tools.content_workbench.api import router as content_workbench_router
from app.tools.video_watermark.api import router as video_watermark_router
from app.tools.content_workbench.styles_api import router as wb_styles_router
from app.tools.ad_studio.api import router as ad_studio_router
from app.tools.ad_studio.admin_api import router as ad_studio_admin_router
from app.tools.editor.api import router as editor_router
from app.tools.showcase.api import router as showcase_router
from app.tools.comment.api import router as comment_router
from app.tools.comment.public_api import router as comment_public_router
from app.tools.desktop_comment.api import router as desktop_comment_router
from app.tools.creation.api import router as creation_router
from app.tools.creation.activity import router as creation_activity_router
from app.tools.creation_templates.api import router as creation_templates_router
from app.tools.content_variants.api import router as content_variants_router
from app.tools.creation.output_api import router as creation_output_router
from app.tools.creation.output_files import router as creation_file_router
from app.tools.script.api import router as script_router
from app.tools.creation.analysis_api import router as analysis_creation_router
from app.tools.content_observation.api import router as content_observation_router
from app.api.wx_miniapp import router as wx_miniapp_router

app = FastAPI(title=settings.brand, version="0.3.0")


@app.middleware("http")
async def limit_llm_request_body(request: Request, call_next):
    if request.url.path != "/api/llm/analyze":
        return await call_next(request)
    max_bytes = 32768
    try:
        declared_length = int(request.headers.get("content-length", "0") or 0)
    except ValueError:
        return JSONResponse({"detail": translate("请求长度格式无效")}, status_code=400)
    if declared_length > max_bytes:
        return JSONResponse({"detail": translate("解析请求过大，请精简内容")}, status_code=413)
    chunks = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_bytes:
            return JSONResponse({"detail": translate("解析请求过大，请精简内容")}, status_code=413)
        chunks.append(chunk)
    request._body = b"".join(chunks)
    return await call_next(request)

# 视频文案二创工作台：素材来源与管理（/api/video-rewrite/*）；ASR/改写/导出后续阶段接入。
app.include_router(video_rewrite_router)
# 视频超清（720P→1440P 超分，BYOK 用户 AK/SK + 平台上海 OSS 中转）：/api/video-upscale/*
app.include_router(video_upscale_router)
# 视频去水印（阿里云 IMS 智能擦除，平台 AK/SK 签名 + 按分钟扣费；无 CYOK）：/api/video-watermark/*
app.include_router(video_watermark_router)
# AI 代理模式（官方 Key 服务端签名转发 + 钱包实时扣费）：/api/proxy/* 与 /api/wallet/*
app.include_router(ai_proxy_router)
# 账号级 AI 生成历史（web 端，取代桌面 localStorage）：/api/gen-history
app.include_router(gen_history_router)
app.include_router(video_insight_router)
# 音色库（web 端，样本存永久 OSS + 复刻代理扣费）：/api/voice-library/*
app.include_router(voice_library_router)
# 数字人素材台 + 合成计划编排 + 产品图写文案：/api/dh/*
# （编排在服务端、执行在客户端——ops 由 planner 产出，各步仍走 /api/proxy/* 各自扣费）
app.include_router(digital_human_router)
app.include_router(digital_human_compose_router)
app.include_router(llm_gateway_router)
# AI 内容工作台（导入 + AI 改写/仿写 + 版本链）：/api/wb/*
app.include_router(content_workbench_router)
# 工作台风格库 M2（用户侧匿名风格列表 + admin 分类/博主/蒸馏/卡片管理）：/api/wb/styles*
app.include_router(wb_styles_router)
# 广告成片工坊（行业样板库 + 风格仿写 + 广告脚本/分镜 + 工程作品库）：/api/ads/*
app.include_router(ad_studio_router)
# 广告成片工坊运营端（行业管理、样板入库/预解析/上架）：/api/ads/admin/*
app.include_router(ad_studio_admin_router)
# 云端剪辑器（EDL 工程 + 命令计划下发 + 云渲染）：/api/v1/editor/*
app.include_router(editor_router)
# 作品广场（用户成片经本人同意 + 审核后公开展示）：/api/v1/showcase/*
app.include_router(showcase_router)
# 评论工具（toolkit-comment 桌面端的控制面）：设备、平台账号、凭据状态：/api/comment/*
# 网页端与桌面端共用同一套 SaaS 身份；每个 endpoint 都按认证上下文的 user_id 过滤。
app.include_router(comment_router)
# 匿名扫码授权邀请（家人不注册 SaaS）：/api/public/comment-invitations/*
# 唯一免登录入口：只认一次性邀请 secret，不接受也不返回任何 user_id。
app.include_router(comment_public_router)
app.include_router(desktop_comment_router)
app.include_router(creation_router)
app.include_router(creation_activity_router)
app.include_router(creation_templates_router)
app.include_router(content_variants_router)
app.include_router(creation_output_router)
app.include_router(creation_file_router)
app.include_router(script_router)
app.include_router(analysis_creation_router)
app.include_router(content_observation_router)
# 微信小程序（toolkit-miniapp）：一键登录 + 微信支付 JSAPI：/api/wx/*
# 入账复用本文件的 _pay_commission 与 billing.activate_subscription，与虎皮椒同一套账。
app.include_router(wx_miniapp_router)

# 前后端分离开发期 CORS
if settings.cors_list():
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_list(),
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


app.add_middleware(LocaleMiddleware)
from fastapi.exceptions import RequestValidationError
from app.core import secret_guard
app.add_middleware(secret_guard.CredentialBoundary)


@app.exception_handler(RequestValidationError)
async def _invalid_request(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": "Invalid request"})


@app.exception_handler(StarletteHTTPException)
async def _localized_http_exception(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": translate_detail(exc.detail)},
                        headers=exc.headers)


# 数据库连接异常（MySQL 连不上 / RDS 空闲断连 / 白名单未放行）统一回 503 而非笼统 500，
# 便于前端提示"数据库暂时不可用，请稍后重试"，也便于运维定位。
@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
async def _db_unavailable_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=503,
        content={"detail": translate("数据库暂时不可用，请稍后重试（后台请检查 MySQL 连接 / RDS 白名单）")},
    )


# Redis 登录态后端不可用（已配 WXV_REDIS_URL 但连不上）统一回 503，
# 覆盖 login/register/下载/鉴权等所有会话调用点，避免暴露为笼统 500。
@app.exception_handler(session_store.SessionBackendError)
async def _session_unavailable_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=503,
        content={"detail": translate("会话服务暂不可用，请稍后重试（后台请检查 Redis 连接）")},
    )


# 前端构建产物目录（Vue 生产托管）
DIST_DIR = Path(__file__).resolve().parent.parent.parent / "web" / "dist"

# 单次充值金额区间（元）
RECHARGE_MIN, RECHARGE_MAX = 5.0, 1000.0


def _uid_from_token(token: str) -> int | None:
    """校验 query 里的下载 token → user_id。Redis 故障抛 SessionBackendError → 全局处理器转 503。"""
    return session_store.resolve(token)


@app.on_event("startup")
async def _startup():
    init_db()
    # 多套部署共用一个库时，下面这些「对整库生效」的后台工作只能由主实例做，
    # 否则会重复执行 / 互相破坏（见 settings.primary_instance 的注释）。
    is_primary = bool(getattr(settings, "primary_instance", False))
    if not is_primary:
        logging.getLogger("startup").warning(
            "本实例以非主实例启动（WXV_PRIMARY_INSTANCE=false）：跳过每日调度与僵尸任务回收")
    if is_primary:
        scheduler.start()   # 应用内每日调度：自动跑元宝 cookie 健康检查（免服务器 cron）
        from app.tools.video_insight.service import start_worker
        await start_worker()
    # 云渲染任务活在内存里的 asyncio task 中，进程重启就没了，但库里状态还停在
    # PENDING/RUNNING。不回收的话它们永远卡着、一直占用户的并发名额，预扣的钱也不结算。
    try:
        from app.tools.editor import service as editor_service
        # ⚠️ 这个回收是整库范围的：会把所有 PENDING/RUNNING 云渲染任务判失败并退款，
        #    不区分是哪个实例发起的。所以只有主实例能做，非主实例做了会误杀对方的任务。
        if is_primary:
            editor_service.reclaim_stale_jobs()
    except Exception:  # noqa: BLE001  回收失败不能挡住启动
        logging.getLogger("editor").exception("回收中断的渲染任务失败")
    # 配了 Redis 就探活一次：尽早暴露误配（连不上则登录/鉴权将 503 直至恢复）
    if session_store.using_redis():
        if session_store.ping():
            logging.getLogger("startup").info("Redis 登录态存储已连接")
        else:
            logging.getLogger("startup").warning(
                "已配置 WXV_REDIS_URL 但 Redis 连接失败：登录/鉴权将不可用，直至 Redis 恢复")


@app.on_event("shutdown")
async def _stop_video_insight_worker():
    from app.tools.video_insight.service import stop_worker
    await stop_worker()


# ---------- 数据模型 ----------
class Credentials(BaseModel):
    username: str
    password: str
    channel: str = "web"   # 登录端：web / desktop / miniapp（single_session 开时按端顶号，各端互不影响）


class RegisterIn(BaseModel):
    username: str
    password: str
    referral_code: Optional[str] = None  # 上线推广码（可选）
    channel: str = "web"   # 注册端：web / desktop / miniapp（注册即登录，同上按端记会话）


class LinkIn(BaseModel):
    url: str


class RechargeIn(BaseModel):
    amount: float
    note: str = ""


class AdminRechargeIn(BaseModel):
    user_id: int
    amount: float
    note: str = ""


class AdminPasswordIn(BaseModel):
    password: str


class AdminDownloadIn(BaseModel):
    allow: bool


class AdminLockIn(BaseModel):
    reason: str = ""          # 锁定原因：会原样写进审计流水，事后查账全靠它


class AdminUnlockIn(BaseModel):
    reason: str = ""
    restore_balance: bool = False   # 是否把锁定时清掉的余额一并还回去


class ChangePasswordIn(BaseModel):
    # 微信一键登录建的账号 password_hash 为空、从没设过密码，这种账号首次设置时
    # 没有「原密码」可填，故此字段可选。是否校验由服务端按 password_hash 判断。
    old_password: str = ""
    new_password: str


class HandoffRedeemIn(BaseModel):
    code: str


class RechargeCreateIn(BaseModel):
    amount: float
    method: str = "wechat"   # wechat / alipay


class SubscribeIn(BaseModel):
    tool: str
    plan_code: str
    period: str = "monthly"  # monthly / yearly
    method: str = "wechat"


class RedeemIn(BaseModel):
    code: str


class RedemptionBatchIn(BaseModel):
    plan_code: str
    period: str = "monthly"        # monthly / yearly
    count: int = 1
    tool: str = ""                 # 留空则默认取 plan_code
    redeem_deadline: Optional[str] = None  # 兑换截止：YYYY-MM-DD / ISO；留空=不限
    note: str = ""


class ApiKeyIn(BaseModel):
    name: str = ""


class PlanUpdateIn(BaseModel):
    name_en: Optional[str] = None
    name: Optional[str] = None
    monthly_price: Optional[float] = None
    monthly_quota: Optional[int] = None
    is_unlimited: Optional[bool] = None
    annual_discount: Optional[float] = None
    sort: Optional[int] = None
    enabled: Optional[bool] = None


class ResolveIn(BaseModel):
    url: str = ""                        # 单条链接（兼容旧调用）
    urls: Optional[list[str]] = None     # 批量：传多个链接，返回 {results:[...]}


class CookieUpdateIn(BaseModel):
    name: Optional[str] = None
    cookie: Optional[str] = None
    storage_state: Optional[str] = None
    enabled: Optional[bool] = None
    note: Optional[str] = None


class SettingItemIn(BaseModel):
    key: str
    value: str = ""


class SettingsUpdateIn(BaseModel):
    items: list[SettingItemIn]


# ---------- 基础 ----------
@app.get("/health")
async def health():
    return {"ok": True, "cookie_configured": bool(settings.yuanbao_cookie),
            **session_store.status()}   # session_backend=redis/db + redis_ok


# ---------- 认证 ----------
@app.post("/api/register")
def register(body: RegisterIn):
    if not store.feature_enabled("allow_register"):
        raise HTTPException(403, "已关闭注册")
    if not body.username or not body.password:
        raise HTTPException(422, "用户名/密码不能为空")
    with get_session() as s:
        if s.exec(select(User).where(User.username == body.username)).first():
            raise HTTPException(409, "用户名已存在")
        referrer_id = None
        if body.referral_code:
            ref = s.exec(select(User).where(User.referral_code == body.referral_code)).first()
            if ref:
                referrer_id = ref.id
        ph, salt = hash_password(body.password)
        # No default membership grant without explicit configuration.
        u = User(username=body.username, password_hash=ph, salt=salt,
                 referrer_id=referrer_id, referral_code=gen_referral_code(s),
                 is_svip=store.get_bool("reg_default_svip", settings.reg_default_svip))
        s.add(u); s.commit(); s.refresh(u)
        tok = session_store.create(u.id, body.channel)   # 登录态入 Redis（未配则回落 User.token）
        return {"token": tok, "username": u.username, "balance": u.balance,
                "is_admin": u.is_admin, "is_svip": u.is_svip}


@app.post("/api/login")
def login(body: Credentials):
    with get_session() as s:
        u = s.exec(select(User).where(User.username == body.username)).first()
        if not u or not verify_password(body.password, u.password_hash, u.salt):
            raise HTTPException(401, "用户名或密码错误")
        # 密码对了才提示锁定：账号不存在/密码错一律回「用户名或密码错误」，
        # 否则这个接口就成了「探测哪些账号被锁」的口子。
        if user_lock.is_locked(s, u.id):
            raise HTTPException(403, user_lock.LOCKED_DETAIL)
        tok = session_store.create(u.id, body.channel)   # 按端顶号：只挤同端旧会话，另一端不掉线
        return {"token": tok, "username": u.username, "balance": u.balance,
                "is_admin": u.is_admin, "is_svip": u.is_svip}


@app.get("/api/me")
def me(user: User = Depends(get_current_user)):
    # 服务端算三级身份（guest/vip/svip）与会员到期，前端据此显隐下载/开放平台，
    # 避免前端自己拼装（会员记录未加载完时误判成游客）。
    with get_session() as s:
        level = billing.user_level(s, user)
        ent = billing.active_membership(s, user.id)
        member_expire = ent.expire_at.isoformat() if ent and ent.expire_at else None
    return {"id": user.id, "username": user.username,
            # 金额一律四舍五入到 2 位小数下发，避免前端直显出 40.809999999999995
            "balance": round(user.balance, 2),                       # 真实余额
            "commission_balance": round(user.commission_balance, 2), # 分销余额（不可提现）
            "total_balance": round(user.balance + user.commission_balance, 2),  # 合计显示
            "referral_code": user.referral_code,
            "is_admin": user.is_admin,
            "is_svip": bool(getattr(user, "is_svip", False)),   # SVIP 开关（未叠加会员有效性）
            "user_level": level,                # guest / vip / svip（管理员恒 svip；已叠加会员有效性）
            "is_member": level != "guest",      # 会员是否有效（管理员视为有效）
            "member_expire": member_expire,     # 全平台VIP 到期时间（ISO），无则 null
            # 是否设过密码：false 表示微信一键登录建的号，前端应显示「设置密码」而非「修改密码」，
            # 且解绑微信前必须先引导设密码
            "has_password": bool(user.password_hash),
            "export_cost": store.get_float("export_cost", settings.export_cost)}


@app.get("/api/client-keys", include_in_schema=False)
def client_keys(user: User = Depends(get_current_user)):
    raise HTTPException(410, "Use authenticated server operations", headers={"Cache-Control": "no-store"})


# ---------- 平台 SK 消耗记账 + 风控 ----------
class SkReportIn(BaseModel):
    feature: str = ""     # asr_cloud / tts / voice_enroll / retalk（见 sk_usage.FEATURES）
    model: str = ""
    units: float = 0.0    # 用量（秒/字符/次）
    note: str = ""        # 素材名/文本摘要等（截断存 200 字）


@app.post("/api/sk-usage/report")
def sk_usage_report(body: SkReportIn, user: User = Depends(get_current_user)):
    """桌面端动用「平台内置 Key」前的事前记账 + 风控判定。

    返回 {allowed, reason}：allowed=false 时客户端不得发起云调用（被限制 / 超每日上限）。
    拒绝也会落 denied 记录（撞墙行为是风控信号）。
    """
    from app.core import sk_usage
    if body.feature not in sk_usage.FEATURES:
        raise HTTPException(400, f"未知 feature：{body.feature}")
    with get_session() as s:
        allowed, reason = sk_usage.check_and_record(
            s, user, feature=body.feature, model=body.model, units=body.units,
            note=body.note, channel="desktop")
    return {"allowed": allowed, "reason": reason}


@app.get("/api/admin/sk-usage/summary")
def admin_sk_summary(days: int = 7, admin: User = Depends(require_admin)):
    """按用户聚合近 N 天平台 SK 用量（估算成本降序=风险优先），供运营后台『SK 消耗』页。"""
    from app.core import sk_usage
    with get_session() as s:
        rows = sk_usage.summary(s, days)
    return {"rows": rows, "days": days, "features": {k: translate(v["label"]) for k, v in sk_usage.FEATURES.items()},
            "daily_limit": int(store.get_float("sk_daily_limit", settings.sk_daily_limit))}


@app.get("/api/admin/sk-usage")
def admin_sk_usage(user_id: int = 0, limit: int = 50, offset: int = 0,
                   admin: User = Depends(require_admin)):
    """SK 消耗明细（新→旧，可按用户过滤），供后台查看单个用户的行为轨迹。"""
    from app.core.db import SkUsage
    limit = min(max(int(limit), 1), 200)
    offset = max(int(offset), 0)
    with get_session() as s:
        q = select(SkUsage)
        if user_id:
            q = q.where(SkUsage.user_id == user_id)
        total = int(s.exec(select(func.count(SkUsage.id)).where(SkUsage.user_id == user_id)
                           if user_id else select(func.count(SkUsage.id))).one())
        rows = s.exec(q.order_by(SkUsage.id.desc()).offset(offset).limit(limit)).all()
        return {"total": total, "rows": [{
            "id": r.id, "user_id": r.user_id, "username": r.username, "feature": r.feature,
            "model": r.model, "units": r.units, "unit_type": r.unit_type, "est_cost": r.est_cost,
            "status": r.status, "note": r.note, "channel": r.channel, "created_at": str(r.created_at),
        } for r in rows]}


class SkBanIn(BaseModel):
    user_id: int
    banned: bool = True
    reason: str = ""


@app.post("/api/admin/sk-ban")
def admin_sk_ban(body: SkBanIn, admin: User = Depends(require_admin)):
    """限制 / 解除某用户使用平台内置 AI 能力（限制后不下发 Key、所有 SK 类调用一律拒绝）。"""
    from app.core.db import SkBan
    with get_session() as s:
        existing = s.exec(select(SkBan).where(SkBan.user_id == body.user_id)).first()
        if body.banned:
            if not existing:
                s.add(SkBan(user_id=body.user_id, reason=(body.reason or "")[:200], created_by=admin.id))
                s.commit()
            return {"ok": True, "banned": True}
        if existing:
            s.delete(existing); s.commit()
        return {"ok": True, "banned": False}


@app.post("/api/me/password")
def change_my_password(body: ChangePasswordIn, user: User = Depends(get_current_user)):
    """当前用户自助修改密码；password_hash 为空的账号走「首次设置密码」，不校验原密码。

    为什么要有「首次设置」这条路径：微信一键登录建的账号没有密码（password_hash=""），
    verify_password 对空 hash 恒不通过，否则这类用户永远设不上密码 —— 而解绑微信前
    必须先有密码，不然解绑完就把自己锁在门外了（见 /api/wx/mp/unbind）。
    调用方已经过 token 鉴权，这里不校验原密码是安全的。

    改后不踢自己下线，保持当前会话有效。
    """
    new = (body.new_password or "").strip()
    if len(new) < 6:
        raise HTTPException(422, "新密码至少 6 位")
    with get_session() as s:
        u = s.get(User, user.id)
        if not u:
            raise HTTPException(404, "账号不存在")
        if u.password_hash:
            if new == (body.old_password or ""):
                raise HTTPException(422, "新密码不能与原密码相同")
            if not verify_password(body.old_password or "", u.password_hash, u.salt):
                raise HTTPException(400, "原密码错误")
        ph, salt = hash_password(new)
        u.password_hash, u.salt = ph, salt
        s.add(u); s.commit()
    return {"ok": True}


# ---------- 跨端一键登录（网页 → 桌面客户端，免二次输密码） ----------
@app.post("/api/auth/handoff/create")
def handoff_create(user: User = Depends(get_current_user)):
    """已登录用户生成一次性登录码，用于把登录态带到桌面客户端。"""
    code = session_store.create_handoff(user.id)
    return {"code": code, "expires_in": session_store.HANDOFF_TTL}


@app.post("/api/auth/handoff/redeem")
def handoff_redeem(body: HandoffRedeemIn):
    """桌面端用登录码换取新会话 token（本接口无需已登录）。"""
    uid = session_store.redeem_handoff(body.code)
    if not uid:
        raise HTTPException(400, "登录码无效或已过期")
    with get_session() as s:
        u = s.get(User, uid)
        if not u:
            raise HTTPException(400, "用户不存在")
        # 登录码是锁定前签发的也不认：换 token 这一步再判一次
        if user_lock.is_locked(s, u.id):
            raise HTTPException(403, user_lock.LOCKED_DETAIL)
        tok = session_store.create(u.id, "desktop")   # 一键登录码只用于桌面端；按端顶号不影响网页端在线
        return {"token": tok, "username": u.username, "balance": u.balance,
                "is_admin": u.is_admin, "is_svip": u.is_svip}


# ---------- 充值 ----------
@app.post("/api/recharge")
def recharge(body: RechargeIn, user: User = Depends(get_current_user)):
    if not (RECHARGE_MIN <= body.amount <= RECHARGE_MAX):
        raise HTTPException(422, f"充值金额需在 {int(RECHARGE_MIN)}-{int(RECHARGE_MAX)} 元之间")
    if not store.get_bool("recharge_test_mode", settings.recharge_test_mode):
        # 生产：此处应创建订单并跳转支付，支付回调再加余额（需你接入微信支付/支付宝）
        raise HTTPException(501, "未接入真实支付：请在支付回调中为用户加余额")
    with get_session() as s:
        u = s.get(User, user.id)
        u.balance = round(u.balance + body.amount, 2)
        s.add(u)
        s.add(RechargeRecord(user_id=u.id, amount=body.amount, method="test", note=body.note or "测试充值"))
        _pay_commission(s, u, body.amount)
        s.commit(); s.refresh(u)
        return {"balance": round(u.balance, 2), "commission_balance": round(u.commission_balance, 2),
                "total_balance": round(u.balance + u.commission_balance, 2),
                "message": translate("测试充值成功（生产需接支付）")}


def _pay_commission(s, recharging_user: User, amount: float) -> None:
    """下线充值 → 给其上线返 10% 佣金（进上线的分销余额，不可提现）。"""
    if not recharging_user.referrer_id:
        return
    upline = s.get(User, recharging_user.referrer_id)
    if not upline or upline.id == recharging_user.id:
        return
    commission = round(amount * COMMISSION_RATE, 2)
    if commission <= 0:
        return
    upline.commission_balance = round(upline.commission_balance + commission, 2)
    s.add(upline)
    s.add(CommissionRecord(user_id=upline.id, from_user_id=recharging_user.id,
                           from_username=recharging_user.username,
                           recharge_amount=amount, amount=commission))


# ---------- 真实支付（虎皮椒） ----------
# 当前开放的在线支付方式——唯一开关，前端两个支付弹窗都读 /api/config.methods 渲染，
# 下单接口也按它拦截。支付宝尚未对接（虎皮椒侧支付宝通道未开通），故暂不放开；
# 等支付宝通道开通后，把 "alipay" 加回本列表即可，前后端无需再改别处。
PAY_METHODS = ["wechat"]
PAY_METHOD_LABEL = {"wechat": "微信支付", "alipay": "支付宝"}


def _check_pay_method(method: str) -> None:
    """拦住未开放的支付方式——前端禁用只是提示，绕过前端直接打接口也必须被拒。"""
    if method not in PAY_METHODS:
        raise HTTPException(400, f"暂不支持{PAY_METHOD_LABEL.get(method, method)}，请使用"
                                 f"{'、'.join(PAY_METHOD_LABEL.get(m, m) for m in PAY_METHODS)}")


@app.get("/api/config")
def pay_config(client: str = Depends(get_client)):
    return {"brand": store.get_str("brand", settings.brand),
            "recharge_test_mode": store.get_bool("recharge_test_mode", settings.recharge_test_mode),
            "payment_enabled": bool(store.get_str("hupijiao_appid") and store.get_str("hupijiao_secret")),
            "methods": PAY_METHODS,
            "method_labels": PAY_METHOD_LABEL,
            "result_ttl_hours": int(getattr(settings, "result_ttl_hours", 24) or 24),
            # **本端**的非会员每日免费下载次数（0=关闭，下载仍是会员功能）。
            # 本接口不需要登录：游客没有会话，端取自 X-Client 请求头（各客户端自己带），
            # 拿不到就按网页端算。小程序用它决定首页「一键下载」入口显不显示、角标写多少。
            "client": client,
            "free_download_daily": _free_download.daily_limit("guest", client),
            # **未登录游客**每天几次（小程序免费开放，见 app/core/guest.py）。
            # 0 = 本端不开放免登录下载，前端回到「先登录」的老口径。
            "guest_download_daily": _free_download.daily_limit(guest_store.LEVEL, client)}


def _caller_level(user: Optional[User]) -> str:
    """调用方的三级身份：guest / vip / svip（未登录=guest，管理员恒 svip）。

    供工具可见性与下线工具放行判断复用，口径与 /api/me 下发的 user_level 完全一致。
    """
    if not user:
        return "guest"
    with get_session() as s:
        return billing.user_level(s, user)


def _allow_disabled_for(user: Optional[User], tool_id: str, client: str = "web") -> bool:
    """已下线工具是否对该调用方放行（传给 _validate_tool 的 allow_disabled）。

    - 管理员：全部放行（隐藏自用通道，见 docs/视频号采集-内部自用.md）
    - `svip_only` 的工具（目前只有视频号）：按 free_download.channels_allowed——工作区各端只放行
      有效 SVIP，开放平台（client=openapi）放行会员有效的 VIP／SVIP
    - 其余调用方 / 其他下线工具：一律不放行 → _validate_tool 抛 404「工具不存在或已下线」
    """
    if not user:
        return False
    if user.is_admin:
        return True
    return registry.is_svip_only(tool_id) and _free_download.channels_allowed(_caller_level(user), client)


@app.get("/api/tools")
def tools(scope: str = "", user: User | None = Depends(get_current_user_optional)):
    """平台工具列表（两端「一键下载 / 文本解析」的平台标签、首页卡片都读这里）。

    公开接口：未登录也能调（官网首页就在用），此时只返回 enabled 的工具。
    登录后按身份放行 `svip_only` 的下线工具——目前只有视频号，SVIP 与管理员才看得到。
    `scope=openapi` 只给开放平台文档页用：按开放平台口径列出（VIP／SVIP 也带视频号），
    与该账号 AK/SK 调 /openapi/v1/tools 看到的一致；工作区入口一律不传。
    """
    client = "openapi" if scope == "openapi" else "web"
    return translate_metadata({"tools": registry.list_tools(level=_caller_level(user), client=client)})


@app.get("/api/ai-tools")
def ai_tools(include_disabled: bool = False):
    """AI 代理类工具（web 端「AI 创作」分区卡片/侧栏渲染用）。

    include_disabled=True 时连未上线的占位项一并返回（前端可灰显「即将上线」）。
    """
    return translate_metadata({"tools": registry.list_ai_tools(include_disabled=include_disabled),
            "groups": registry.list_ai_groups(include_disabled=include_disabled),
            "standalone": registry.list_standalone_tools()})


@app.post("/api/recharge/create")
async def recharge_create(body: RechargeCreateIn, user: User = Depends(get_current_user)):
    if not (RECHARGE_MIN <= body.amount <= RECHARGE_MAX):
        raise HTTPException(422, f"充值金额需在 {int(RECHARGE_MIN)}-{int(RECHARGE_MAX)} 元之间")
    _check_pay_method(body.method)
    if not (store.get_str("hupijiao_appid") and store.get_str("hupijiao_secret")):
        raise HTTPException(501, "未配置支付")
    order_no = f"R{int(time.time())}{secrets.token_hex(3)}"
    with get_session() as s:
        s.add(PayOrder(order_no=order_no, user_id=user.id, amount=body.amount, method=body.method))
        s.commit()
    resp = await hupijiao.create_payment(order_no, f"{body.amount:.2f}",
                                         f"充值{body.amount}", body.method)
    if str(resp.get("errcode")) != "0":
        raise HTTPException(502, "Payment provider unavailable")
    with get_session() as s:
        o = s.exec(select(PayOrder).where(PayOrder.order_no == order_no)).first()
        o.provider_id = str(resp.get("openid", "")); s.add(o); s.commit()
    return {"order_no": order_no, "url": resp.get("url"),
            "url_qrcode": resp.get("url_qrcode"), "method": body.method}


@app.post("/api/pay/notify")
async def pay_notify(request: Request):
    """虎皮椒异步回调：验签 → 标记订单已付 → 加余额 + 返佣。返回 'success'。"""
    form = dict((await request.form()))
    if not hupijiao.verify(form, store.get_str("hupijiao_secret", settings.hupijiao_secret)):
        return PlainTextResponse("fail")
    order_no = form.get("trade_order_id") or form.get("out_trade_order") or ""
    with get_session() as s:
        o = s.exec(select(PayOrder).where(PayOrder.order_no == order_no)).first()
        if not o:
            return PlainTextResponse("success")   # 未知订单，避免重试风暴
        if o.status == "paid":
            return PlainTextResponse("success")   # 幂等
        o.status = "paid"; o.paid_at = datetime.utcnow(); s.add(o)
        if o.kind == "subscription":
            # 订阅：开通/升级对应工具的套餐（不加余额、不返佣）
            billing.activate_subscription(s, o.user_id, o.tool, o.plan_code, o.period,
                                          source=o.method or "paid", amount=o.amount, order_no=order_no)
            s.add(RechargeRecord(user_id=o.user_id, amount=o.amount, method=o.method,
                                 note=f"订阅 {o.tool}/{o.plan_code}/{o.period} {order_no}"))
        else:
            u = s.get(User, o.user_id)
            u.balance = round(u.balance + o.amount, 2); s.add(u)
            s.add(RechargeRecord(user_id=u.id, amount=o.amount, method=o.method, note=f"虎皮椒 {order_no}"))
            _pay_commission(s, u, o.amount)
        s.commit()
    return PlainTextResponse("success")


@app.get("/api/recharge/status/{order_no}")
def recharge_status(order_no: str, user: User = Depends(get_current_user)):
    with get_session() as s:
        o = s.exec(select(PayOrder).where(PayOrder.order_no == order_no)).first()
        if not o or o.user_id != user.id:
            raise HTTPException(404, "订单不存在")
        u = s.get(User, user.id)
        return {"status": o.status, "amount": round(o.amount, 2),
                "total_balance": round(u.balance + u.commission_balance, 2)}


# ---------- 使用记录 ----------
@app.get("/api/usage")
def usage(user: User = Depends(get_current_user), limit: int = 50):
    with get_session() as s:
        rows = s.exec(select(UsageRecord).where(UsageRecord.user_id == user.id,
                                              UsageRecord.tool != "video-download")
                      .order_by(UsageRecord.id.desc()).limit(limit)).all()
        return {"total": len(rows), "rows": [r.model_dump() for r in rows]}


@app.get("/api/referral")
def referral(user: User = Depends(get_current_user)):
    """我的分销：推广码、下线列表、佣金明细与合计。"""
    with get_session() as s:
        u = s.get(User, user.id)
        downlines = s.exec(select(User).where(User.referrer_id == u.id)
                           .order_by(User.id.desc())).all()
        comms = s.exec(select(CommissionRecord).where(CommissionRecord.user_id == u.id)
                       .order_by(CommissionRecord.id.desc()).limit(100)).all()
        total_commission = round(sum(c.amount for c in comms), 2)
        return {
            "referral_code": u.referral_code,
            "commission_rate": COMMISSION_RATE,
            "commission_balance": u.commission_balance,
            "total_commission_earned": total_commission,
            "downline_count": len(downlines),
            "downlines": [{"username": d.username, "created_at": str(d.created_at)} for d in downlines],
            "records": [{"from_username": c.from_username, "recharge_amount": c.recharge_amount,
                         "amount": c.amount, "created_at": str(c.created_at)} for c in comms],
        }


# ---------- 导出（通用：计费 + 解析 + 落盘 + 记录） ----------
def _require_private_download_access(session, user, tool_id: str, client: str = "web"):
    """Check current server membership again for private results and queued work.

    视频号成品：工作区只给有效 SVIP，开放平台（client=openapi）给会员有效的 VIP／SVIP。
    """
    if registry.is_svip_only(tool_id) and (
            not user or not _free_download.channels_allowed(billing.user_level(session, user), client)):
        raise HTTPException(404, "内容不存在或当前不可用")


def _require_cached_download_access(name: str, user_id: int | None, client: str = "web"):
    """All cache readers share ownership and live membership checks."""
    from app.pipeline.exporter import is_private_export_name, is_public_export_name
    with get_session() as s:
        private_rows = s.exec(select(CollectTask).where(
            CollectTask.download == f"/download/{name}.mp4",
            CollectTask.tool == "video-download")).all()
        if private_rows or is_private_export_name(name):
            if not user_id or not any(row.user_id == user_id for row in private_rows):
                raise HTTPException(404, "成品不存在或当前不可用")
            _require_private_download_access(s, s.get(User, user_id), "video-download", client)
        elif not is_public_export_name(name):
            ordinary = s.exec(select(CollectTask.id).where(
                CollectTask.download == f"/download/{name}.mp4",
                CollectTask.tool.in_(["douyin", "xhs", "kuaishou", "bilibili"]),
                CollectTask.status == "success")).first()
            if ordinary is None:
                # Unknown legacy/orphan files may be private: require reparsing
                # rather than inferring public access from a missing task row.
                raise HTTPException(404, "成品不存在或需重新解析")


def _validate_tool(tool_id: str, allow_disabled: bool = False):
    """校验工具可用并返回解析器。

    `allow_disabled=True` 时放行已下线工具（如视频号 video-download，对外隐藏但解析代码保留）。
    该标志由 `_allow_disabled_for(user, tool_id)` 计算：管理员全放行，SVIP 只放行 svip_only 的，
    其余调用方对已下线工具一律 404。
    """
    tool = registry.get_tool(tool_id)
    if not tool or (not tool.get("enabled", True) and not allow_disabled):
        raise HTTPException(404, "工具不存在或已下线")
    resolver = registry.get_resolver(tool_id)
    if not resolver:
        raise HTTPException(500, "该工具未配置解析器")
    return resolver


def _check_billing(user_id: int, tool_id: str, client: str = _free_download.DEFAULT_CLIENT):
    """事前校验，返回 grant；不足抛 HTTPException。

    身份门禁分三档，判定本身在 `app/core/free_download.decide`（纯函数，有穷举单测）：
      - **视频号**（`svip_only`，目前只有 video-download）：工作区只给「会员有效 + is_svip」，
        开放平台（client=openapi）给会员有效的 VIP／SVIP（2026-10-02 用户批准）；
        腾讯对视频号查得严，**永远不吃**下面的每日免费额度。
      - 其余工具按「guest/vip/svip × web/desktop/miniapp/mobile/openapi」矩阵判定。
        -1=不限、0=禁止、正数=当前端每天成功下载上限；各端独立计数。

    「提取视频文案」不走本校验（另见 video_rewrite 的 _require_member）。
    """
    with get_session() as s:
        u = s.get(User, user_id)
        # 管理员一律放行且不计费（与 oss_billing「管理员不计费」同一约定）。这里直接发免费
        # grant 而不是走 billing.check —— 没给自己开过 VIP 的管理账号会被 free 档 0 配额拒掉。
        if u.is_admin:
            return billing.Grant(mode="subscription", billing="free", plan_code="free",
                                 daily_free=True)

        svip_only = registry.is_svip_only(tool_id)
        level = billing.user_level(s, u)
        limit = _free_download.daily_limit(level, client)
        need_count = limit > 0
        verdict = _free_download.decide(
            is_admin=False,
            level=level,
            svip_only=svip_only,
            limit=limit,
            used_today=_free_download.today_downloads(s, u.id, client) if need_count else 0,
            client=client,
        )
        if not verdict.allowed:
            raise HTTPException(verdict.code, verdict.message)
        if verdict.free_quota:
            # 非会员的每日免费额度：不能走 billing.check（free 档配额为 0，必被拒）。
            # entitlement_id 留空 → consume() 不自增「终身免费次数」，当日用量一律以
            # UsageRecord 为准（失败的导出不写 success 行，天然不占额度）。
            return billing.Grant(mode="subscription", billing="free", plan_code="free",
                                 daily_free=True)
        try:
            return billing.check(s, u, tool_id)
        except billing.BillingError as e:
            raise HTTPException(e.code, e.message)


def _archived_public_url(archived: str) -> Optional[str]:
    """把归档相对路径拼成公网直链（CDN/OSS 绑定域名）。

    公网基址以 .env 的 WXV_DOWNLOAD_DOMAIN（settings.download_domain）为准——这是部署级配置，
    随环境走、改 .env.{env} 重启即生效，不被库里可能残留的旧值压住。仅当 .env 未配时才回落到
    库内『系统设置』的 download_domain。未配域名或无归档路径时返回 None（前端回落到 app 的 token 链）。
    """
    if not archived:
        return None
    base = (settings.download_domain or store.get_str("download_domain", "")).rstrip("/")
    if not base:
        return None
    from urllib.parse import quote
    return f"{base}/{quote(archived)}"


async def _do_export(user_id: int, tool_id: str, url: str, grant, channel: str = "web",
                     track: bool = True) -> dict:
    """解析 + 落盘 + 扣减 + 记录 + 归档（grant 需已通过校验）。

    track=True 时顺带补一条 status=success 的 CollectTask，让「任务」列表
    等于这个账号下载过的全部作品。异步采集任务（`_run_task`）自己已经有
    任务行了，必须传 track=False，否则一次采集会留下两条记录。
    """
    with get_session() as s:
        _require_private_download_access(s, s.get(User, user_id), tool_id, channel)
    resolver = registry.get_resolver(tool_id)
    try:
        v = await resolver(url)
        with get_session() as s:
            _require_private_download_access(s, s.get(User, user_id), tool_id, channel)
        if not registry.is_svip_only(tool_id):
            from app.pipeline.exporter import mark_public_export
            mark_public_export(v.export_id)
        path = await export(v)
    except CookieExpired as e:
        _record_usage(user_id, url, "", 0, 0, "failed", f"cookie失效: {e}", tool_id, grant.billing, channel)
        raise HTTPException(503, f"服务不可用（cookie 失效）: {e}")
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        _record_usage(user_id, url, "", 0, 0, "failed", str(e), tool_id, grant.billing, channel)
        raise HTTPException(422, f"导出失败: {e}")

    size = path.stat().st_size
    with get_session() as s:
        u = s.get(User, user_id)
        _require_private_download_access(s, u, tool_id, channel)
        billing.consume(s, u, tool_id, grant)
        s.add(UsageRecord(user_id=user_id, tool=tool_id, link=url, title=v.title,
                          size=size, cost=grant.cost, status="success",
                          billing=grant.billing, channel=channel))
        s.commit()
        if grant.mode == "subscription":
            info = billing.entitlement_view(s, user_id, tool_id)
        else:
            u2 = s.get(User, user_id)
            info = {"balance": round(u2.balance + u2.commission_balance, 2)}

    # 组织化归档（按 平台/作者，MD5 去重）——非致命
    friendly, archived, archived_url = None, None, None
    try:
        if not registry.is_svip_only(tool_id):
            from app.pipeline import media
            arch = media.archive(tool_id, path, title=v.title, author=v.nickname)
            friendly, archived = arch["filename"], arch["rel_path"]
            archived_url = _archived_public_url(archived)
        # Private exports use the authenticated download route, never a newly
        # published OSS URL which would outlive a membership revocation.
    except Exception:  # noqa: BLE001
        pass
    name = export_id_to_name(v.export_id)
    download = f"/download/{name}.mp4"

    # 同步补一条 CollectTask（status=success）——这样「任务」列表 = 这个账号下载过的
    # 全部作品，而不只是走 POST /api/tasks 建的异步采集任务。小程序 2026-09 起首页
    # 聚合解析、不再有「新建任务」入口，不补这条的话它的任务页会永远是空的。
    #   · UsageRecord 顶不上：它没有 download/archived 字段，前端渲染不出保存按钮；
    #   · 游客（/api/guest/export）不记 —— 没有账号，没地方挂；
    #   · 非致命：建不出来只影响历史列表，下载本身已经成了，不能因此把请求打失败。
    if track:
        try:
            with get_session() as s:
                s.add(CollectTask(user_id=user_id, tool=tool_id, url=url, status="success",
                                  title=v.title or "", nickname=v.nickname or "", size=size,
                                  download=download, filename=friendly or "",
                                  archived=archived or "", channel=channel,
                                  finished_at=datetime.utcnow()))
                s.commit()
        except Exception:  # noqa: BLE001
            if registry.is_svip_only(tool_id):
                raise HTTPException(503, "导出记录保存失败，请稍后重试")

    return {"tool": tool_id, "title": v.title, "nickname": v.nickname, "size": size,
            "download": download, "filename": friendly, "archived": archived,
            "archived_url": archived_url, "export_id": v.export_id,
            "billing": grant.billing, "billing_info": info}


async def _run_tool_export(user_id: int, tool_id: str, url: str, channel: str = "web",
                           client: str = _free_download.DEFAULT_CLIENT) -> dict:
    """同步导出：校验工具 → 计费校验（下载仅 SVIP）→ 执行。供网页端与开放平台复用。

    网页端（channel=web，无 CYOK）叠加 OSS 存储计费：每人每天前 N 次免费、超出 ¥/次从余额扣
    （见 app/core/oss_billing.py）。成功结算、失败退回且不占当日额度；管理员不计费。
    走「非会员每日免费下载额度」的这次（grant.daily_free）同样不收存储费——否则免费用户
    在 oss_free_daily 用尽后会被扣 ¥/次，说好的免费就成了假的。
    """
    with get_session() as s:
        _caller = s.get(User, user_id)
    # 已下线工具：视频号(svip_only) 工作区对 SVIP + 管理员放行、开放平台对 VIP／SVIP 放行，
    # 其余下线工具仍只走管理员自用通道。下载本身的门禁在下一行 _check_billing 里，两道各管一件事。
    _validate_tool(tool_id, allow_disabled=_allow_disabled_for(_caller, tool_id, client))
    grant = _check_billing(user_id, tool_id, client)
    if channel != "web" or grant.daily_free:
        return await _do_export(user_id, tool_id, url, grant, client)

    from app.core import oss_billing
    with get_session() as s:
        u = s.get(User, user_id)
        try:
            ticket_id = oss_billing.charge_attachment(
                s, u, kind="download", title=url[:120], channel="web").id
        except billing.BillingError as e:
            raise HTTPException(e.code, e.message)
    try:
        res = await _do_export(user_id, tool_id, url, grant, client)
    except Exception:
        with get_session() as s:
            oss_billing.void(s, ticket_id)   # 失败：退回存储费、不占当日免费额度
        raise
    with get_session() as s:
        oss_billing.settle(s, ticket_id)     # 成功：结算存储费
    return res


@app.get("/api/oss-quota")
def api_oss_quota(user: User = Depends(get_current_user)):
    """网页下载/附件的当日免费额度：{free_daily, used, free_remaining, price_per_use}。"""
    from app.core import oss_billing
    with get_session() as s:
        return oss_billing.quota_view(s, user.id)


@app.get("/api/download-quota")
def api_download_quota(user: User = Depends(get_current_user),
                      client: str = Depends(get_client)):
    """**本端**的当日免费下载额度：{client, enabled, free_daily, used, free_remaining, unlimited}。

    enabled=False 表示该端没配额度（下载仍是会员功能），前端据此隐藏额度提示。
    会员/管理员 unlimited=True，不显示剩余次数。与 /api/oss-quota（附件存储费）是两码事。
    used 是当前端的当日成功下载数，各端互不占用额度。
    """
    with get_session() as s:
        u = s.get(User, user.id)
        return _free_download.quota_view(
            s, u.id, level=billing.user_level(s, u), is_admin=bool(u.is_admin), client=client)


@app.post("/api/export/auto")
async def api_export_auto(body: LinkIn, user: User = Depends(get_current_user),
                          client: str = Depends(get_client)):
    """Public aggregation handles enabled ordinary platforms only, for every role."""
    detected = registry.public_download_input(body.url)
    if not detected:
        raise HTTPException(422, "暂不支持这个链接，请粘贴支持平台的作品分享链接")
    tool_id, link = detected
    return await _run_tool_export(user.id, tool_id, link, "web", client)


@app.post("/api/export")
async def api_export(body: LinkIn, user: User = Depends(get_current_user),
                     client: str = Depends(get_client)):
    """兼容旧前端：视频号导出。"""
    return await _run_tool_export(user.id, "video-download", body.url, "web", client)


@app.post("/api/export/{tool_id}")
async def api_export_tool(tool_id: str, body: LinkIn, user: User = Depends(get_current_user),
                          client: str = Depends(get_client)):
    return await _run_tool_export(user.id, tool_id, body.url, "web", client)


# ---------- 免登录（游客）导出：不建账号、按 openid 发额度 ----------
@app.get("/api/guest/quota")
def api_guest_quota(g: dict = Depends(guest_store.get_guest)):
    """游客今日免费额度：{enabled, unlimited, limit, used, remaining}，字段与 /api/download-quota 对齐。"""
    return guest_store.quota_view(g)


@app.post("/api/guest/export")
async def api_guest_export(body: LinkIn, g: dict = Depends(guest_store.get_guest)):
    """未登录游客导出（小程序免费开放）。

    与登录用户那条（`_run_tool_export`）的差别，全部源于「没有 user_id」：
      · 不走 billing/entitlement，也不收 OSS 存储费 —— 游客本来就不计费；
      · 额度与流水记在 GuestDevice / GuestUsage（见 app/core/guest.py），
        失败不占额度（只有成功那次 record(status="success") 才 +1）；
      · 已下线工具一律 404（allow_disabled=False），视频号绝不会走到这条通道。
    结果结构与登录版保持一致，小程序两条链路共用同一段渲染代码。
    """
    detected = registry.public_download_input(body.url)
    if not detected:
        raise HTTPException(422, "暂不支持这个链接，请粘贴支持平台的作品分享链接")
    tool_id, link = detected
    _validate_tool(tool_id)          # 已下线工具（视频号/TikTok）→ 404「工具不存在或已下线」
    guest_store.check(g)             # 额度：0=未开放 403，用完 402

    resolver = registry.get_resolver(tool_id)
    try:
        v = await resolver(link)
        from app.pipeline.exporter import mark_public_export
        mark_public_export(v.export_id)
        path = await export(v)
    except CookieExpired as e:
        guest_store.record(g["id"], tool=tool_id, link=body.url, status="failed",
                           detail=f"cookie失效: {e}", client=g["client"])
        raise HTTPException(503, f"服务不可用（cookie 失效）: {e}")
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        guest_store.record(g["id"], tool=tool_id, link=body.url, status="failed",
                           detail=str(e), client=g["client"])
        raise HTTPException(422, f"导出失败: {e}")

    size = path.stat().st_size
    guest_store.record(g["id"], tool=tool_id, link=body.url, title=v.title or "",
                       size=size, status="success", client=g["client"])

    # 归档（公网直链，小程序优先用它保存到相册）——非致命，失败就回落 token 直链
    friendly = archived = archived_url = None
    try:
        from app.pipeline import media
        arch = media.archive(tool_id, path, title=v.title, author=v.nickname)
        friendly, archived = arch["filename"], arch["rel_path"]
        archived_url = _archived_public_url(archived)
    except Exception:  # noqa: BLE001
        pass
    name = export_id_to_name(v.export_id)
    return {"tool": tool_id, "title": v.title, "nickname": v.nickname, "size": size,
            "download": f"/download/{name}.mp4", "filename": friendly, "archived": archived,
            "archived_url": archived_url, "export_id": v.export_id,
            "billing": "guest", "quota": guest_store.quota_view(guest_store.resolve(g["token"]))}


def _record_usage(user_id, link, title, size, cost, status, detail="",
                  tool="video-download", billing_="per_use", channel="web"):
    with get_session() as s:
        s.add(UsageRecord(user_id=user_id, tool=tool, link=link, title=title, size=size,
                          cost=cost, status=status, detail=detail[:300],
                          billing=billing_, channel=channel))
        s.commit()


# ---------- 采集任务（P6：异步创建 / 状态 / 历史 / 下载） ----------
def _task_set(task_id: int, **fields):
    with get_session() as s:
        t = s.get(CollectTask, task_id)
        if not t:
            return
        for k, v in fields.items():
            setattr(t, k, v)
        s.add(t); s.commit()


async def _run_task(task_id: int, user_id: int, tool_id: str, url: str, grant, channel: str):
    """后台执行采集任务：解析→落盘→扣减→归档，结果写回任务。"""
    _task_set(task_id, status="running")
    try:
        # track=False：本函数外面已经建过任务行了，再让 _do_export 补一条就成了两条
        result = await _do_export(user_id, tool_id, url, grant, channel, track=False)
    except HTTPException as e:
        _task_set(task_id, status="failed", error=str(e.detail)[:300],
                  finished_at=datetime.utcnow())
        return
    except Exception as e:  # noqa: BLE001
        _task_set(task_id, status="failed", error=str(e)[:300], finished_at=datetime.utcnow())
        return
    _task_set(task_id, status="success", title=result.get("title") or "",
              nickname=result.get("nickname") or "", size=result.get("size") or 0,
              download=result.get("download") or "", filename=result.get("filename") or "",
              archived=result.get("archived") or "", finished_at=datetime.utcnow())


def _task_view(t: CollectTask) -> dict:
    return {"id": t.id, "tool": t.tool, "url": t.url, "status": t.status,
            "title": t.title, "nickname": t.nickname, "size": t.size,
            "download": t.download, "filename": t.filename, "archived": t.archived,
            "archived_url": None if registry.is_svip_only(t.tool) else _archived_public_url(t.archived),
            "error": translate(t.error), "created_at": str(t.created_at),
            "finished_at": str(t.finished_at) if t.finished_at else None}


@app.post("/api/tasks")
async def create_task(body: LinkIn, tool: str = Query("video-download"),
                      user: User = Depends(get_current_user),
                      client: str = Depends(get_client)):
    """创建采集任务：先做计费校验（不足立即报错），再后台异步执行。"""
    # 与 _run_tool_export 同一口径：视频号对 SVIP + 管理员放行，其余人 404。
    _validate_tool(tool, allow_disabled=_allow_disabled_for(user, tool))
    grant = _check_billing(user.id, tool, client)   # 立即返回 402 等
    with get_session() as s:
        t = CollectTask(user_id=user.id, tool=tool, url=body.url, status="pending")
        s.add(t); s.commit(); s.refresh(t)
        tid = t.id
    asyncio.create_task(_run_task(tid, user.id, tool, body.url, grant, client))
    return {"id": tid, "status": "pending"}


@app.get("/api/tasks/{task_id}")
def get_task(task_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        t = s.get(CollectTask, task_id)
        if not t or t.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        _require_private_download_access(s, s.get(User, user.id), t.tool)
        return _task_view(t)


@app.get("/api/tasks")
def list_tasks(user: User = Depends(get_current_user), limit: int = 50):
    with get_session() as s:
        rows = s.exec(select(CollectTask).where(CollectTask.user_id == user.id,
                                              CollectTask.tool != "video-download")
                      .order_by(CollectTask.id.desc()).limit(min(limit, 200))).all()
        return {"rows": [_task_view(t) for t in rows]}


@app.get("/api/tasks/{task_id}/download")
def download_task(task_id: int, token: str = Query(...)):
    """按任务下载成品（友好文件名）。token 走 query 便于浏览器直下。"""
    uid = _uid_from_token(token)
    if not uid:
        raise HTTPException(401, "未授权")
    with get_session() as s:
        t = s.get(CollectTask, task_id)
        if not t or t.user_id != uid:
            raise HTTPException(404, "任务不存在")
        _require_private_download_access(s, s.get(User, uid), t.tool)
    if t.status != "success" or not t.download:
        raise HTTPException(409, "任务未完成")
    name = t.download.split("/")[-1].replace(".mp4", "")
    if not re.fullmatch(r"[0-9a-f]{16}", name):
        raise HTTPException(400, "非法文件名")
    _require_cached_download_access(name, uid)
    p = settings.storage_dir / f"{name}.mp4"
    if not p.exists():
        raise HTTPException(404, "成品不存在或已清理")
    return FileResponse(p, media_type="video/mp4", filename=t.filename or f"{name}.mp4")


# ---------- 订阅：开通状态 / 购买 / 测试开通 ----------
@app.get("/api/entitlements")
def entitlements(user: User = Depends(get_current_user)):
    """当前用户在各订阅工具上的等级、配额、剩余、到期。"""
    with get_session() as s:
        rows = [billing.entitlement_view(s, user.id, t["id"])
                for t in registry.list_tools(level=billing.user_level(s, user))
                if t.get("billing_mode") == "subscription"]
    return {"rows": rows}


@app.get("/api/membership-records")
def my_membership_records(user: User = Depends(get_current_user), limit: int = 100):
    """当前用户自己的会员开通记录（逐笔，含本次生效/到期时间）。"""
    with get_session() as s:
        rows = s.exec(select(MembershipRecord)
                      .where(MembershipRecord.user_id == user.id)
                      .order_by(MembershipRecord.id.desc())
                      .limit(min(max(limit, 1), 300))).all()
        return {"rows": [{
            "id": r.id, "tool": r.tool, "plan_code": r.plan_code, "plan_name": r.plan_name,
            "period": r.period, "action": r.action,
            "start_at": str(r.start_at) if r.start_at else None,
            "expire_at": str(r.expire_at) if r.expire_at else None,
            "created_at": str(r.created_at),
        } for r in rows]}


@app.get("/api/plans")
def plans_public():
    """公开套餐档位（供开通对话框展示；含年付折算价）。"""
    from app.core.db import PLAN_ORIGINAL_PRICE
    with get_session() as s:
        rows = s.exec(select(Plan).where(Plan.enabled == True).order_by(Plan.sort)).all()  # noqa: E712
        out = []
        for p in rows:
            scope = "free" if p.code == "free" else ("all" if p.code == "all" else "platform")
            orig = PLAN_ORIGINAL_PRICE.get(p.code, {})
            out.append({
                "code": p.code, "name": display_name(p.name, p.name_en, p.code), "scope": scope,
                "monthly_price": p.monthly_price,
                "monthly_quota": p.monthly_quota, "is_unlimited": p.is_unlimited,
                "annual_discount": p.annual_discount,
                "yearly_price": round(p.monthly_price * 12 * p.annual_discount, 2),
                "original_monthly": orig.get("monthly", 0),
                "original_yearly": orig.get("yearly", 0),
            })
    return {"rows": out}


@app.post("/api/subscribe/create")
async def subscribe_create(body: SubscribeIn, user: User = Depends(get_current_user)):
    """创建订阅支付订单（虎皮椒）。支付成功由 /api/pay/notify 开通。"""
    # plan_code=="all" 为全平台VIP（tool 也传 "all"），不是注册工具，跳过工具校验
    if body.plan_code != "all" and registry.tool_billing_mode(body.tool) != "subscription":
        raise HTTPException(400, "该工具不支持套餐订阅")
    _check_pay_method(body.method)
    if not (store.get_str("hupijiao_appid") and store.get_str("hupijiao_secret")):
        raise HTTPException(501, "未配置支付")
    order_no = f"S{int(time.time())}{secrets.token_hex(3)}"
    with get_session() as s:
        try:
            amount = billing.subscription_price(s, body.plan_code, body.period)
        except billing.BillingError as e:
            raise HTTPException(e.code, e.message)
        plan = get_plan(s, body.plan_code)
        plan_name = plan.name if plan else body.plan_code
        s.add(PayOrder(order_no=order_no, user_id=user.id, amount=amount, method=body.method,
                       kind="subscription", tool=body.tool, plan_code=body.plan_code,
                       period=body.period))
        s.commit()
    title = f"{plan_name}-{'年付' if body.period == 'yearly' else '月付'}"
    resp = await hupijiao.create_payment(order_no, f"{amount:.2f}", title, body.method)
    if str(resp.get("errcode")) != "0":
        raise HTTPException(502, "Payment provider unavailable")
    with get_session() as s:
        o = s.exec(select(PayOrder).where(PayOrder.order_no == order_no)).first()
        o.provider_id = str(resp.get("openid", "")); s.add(o); s.commit()
    return {"order_no": order_no, "amount": amount, "url": resp.get("url"),
            "url_qrcode": resp.get("url_qrcode"), "method": body.method}


@app.post("/api/subscribe/test")
def subscribe_test(body: SubscribeIn, user: User = Depends(get_current_user)):
    """测试模式：立即开通套餐（不走支付）。生产关闭。"""
    if not store.get_bool("recharge_test_mode", settings.recharge_test_mode):
        raise HTTPException(403, "非测试模式，请走支付开通")
    if body.plan_code != "all" and registry.tool_billing_mode(body.tool) != "subscription":
        raise HTTPException(400, "该工具不支持套餐订阅")
    with get_session() as s:
        if not get_plan(s, body.plan_code):
            raise HTTPException(404, "套餐不存在")
        ent = billing.activate_subscription(s, user.id, body.tool, body.plan_code, body.period,
                                            source="test")
        s.add(RechargeRecord(user_id=user.id, amount=0.0, method="test",
                             note=f"测试开通 {body.tool}/{body.plan_code}/{body.period}"))
        s.commit()
        info = billing.entitlement_view(s, user.id, body.tool)
    return {"message": translate("已开通（测试模式）"), "entitlement": info}


@app.post("/api/subscribe/balance")
def subscribe_balance(body: SubscribeIn, user: User = Depends(get_current_user)):
    """用余额支付开通 / 续费套餐：先扣分销余额后扣真实余额，立即生效（同档未过期自动续期延长）。"""
    if body.plan_code != "all" and registry.tool_billing_mode(body.tool) != "subscription":
        raise HTTPException(400, "该工具不支持套餐订阅")
    with get_session() as s:
        if not get_plan(s, body.plan_code):
            raise HTTPException(404, "套餐不存在")
        try:
            amount = billing.subscription_price(s, body.plan_code, body.period)
        except billing.BillingError as e:
            raise HTTPException(e.code, e.message)
        u = s.get(User, user.id)
        total = round(u.balance + u.commission_balance, 2)
        if total < amount:
            raise HTTPException(402, f"余额不足（需 ¥{amount}，当前 ¥{total}），请先充值")
        use_comm = round(min(u.commission_balance, amount), 2)   # 先扣分销余额，再扣真实余额
        u.commission_balance = round(u.commission_balance - use_comm, 2)
        u.balance = round(u.balance - (amount - use_comm), 2)
        s.add(u)
        # 留一条已付订单便于对账（method=balance，不计入"真实支付"收入，见运营报表）
        order_no = f"B{int(time.time())}{secrets.token_hex(3)}"
        s.add(PayOrder(order_no=order_no, user_id=user.id,
                       amount=amount, method="balance", status="paid", kind="subscription",
                       tool=body.tool, plan_code=body.plan_code, period=body.period,
                       paid_at=datetime.utcnow()))
        ent = billing.activate_subscription(s, user.id, body.tool, body.plan_code, body.period,
                                            source="balance", amount=amount, order_no=order_no)
        s.commit(); s.refresh(u)
        info = billing.entitlement_view(s, user.id, body.tool)
        return {"message": translate("已用余额开通"), "entitlement": info,
                "balance": round(u.balance, 2), "commission_balance": round(u.commission_balance, 2),
                "total_balance": round(u.balance + u.commission_balance, 2)}


# ---------- 兑换码：用户兑换 + 管理端批量生成/查询/停用 ----------
def _parse_redeem_deadline(v: Optional[str]) -> Optional[datetime]:
    """解析兑换截止时间：接受 'YYYY-MM-DD'、'YYYY-MM-DD HH:MM:SS'、ISO；空值=不限。"""
    if not v:
        return None
    s = str(v).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s)
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "兑换截止时间格式无效（用 YYYY-MM-DD 或 ISO）")


@app.post("/api/redeem")
def redeem(body: RedeemIn, user: User = Depends(get_current_user)):
    """用户兑换：校验码 → 原子置为已用（防并发重复）→ 复用订阅体系按 plan_code+period 开通/续期。"""
    code = (body.code or "").strip().upper()
    if not code:
        raise HTTPException(400, "请输入兑换码")
    now = datetime.utcnow()
    with get_session() as s:
        # 行锁：并发兑换同一码时，后者阻塞到前者提交，再读到 used → 拒绝
        rc = s.exec(select(RedemptionCode).where(RedemptionCode.code == code)
                    .with_for_update()).first()
        if not rc:
            raise HTTPException(404, "兑换码不存在")
        if rc.status == "used":
            raise HTTPException(409, "兑换码已被使用")
        if rc.status == "disabled":
            raise HTTPException(409, "兑换码已停用")
        if rc.redeem_deadline and now > rc.redeem_deadline:
            raise HTTPException(410, "兑换码已过兑换截止时间")
        plan_code, period = rc.plan_code, rc.period   # commit 会过期 rc 属性，先取本地值
        if not get_plan(s, plan_code):
            raise HTTPException(404, "兑换码对应套餐不存在或已下线")
        tool = rc.tool or plan_code
        rc.status = "used"
        rc.used_by = user.id
        rc.used_at = now
        s.add(rc)
        # 开通/续期：与线上支付走同一 activate_subscription（source=redeem，order_no=code）；内部会 commit
        billing.activate_subscription(s, user.id, tool, plan_code, period,
                                      source="redeem", order_no=code)
        info = billing.entitlement_view(s, user.id, tool)
    return {"message": translate("兑换成功"), "plan_code": plan_code, "period": period,
            "tool": tool, "entitlement": info}


@app.post("/api/admin/redemption/batch")
def admin_redemption_batch(body: RedemptionBatchIn, admin: User = Depends(require_admin)):
    """批量生成兑换码：指定套餐/时长/数量/兑换截止时间，返回码列表（供导出分发）。"""
    n = max(1, min(int(body.count or 1), 1000))
    tool = (body.tool or body.plan_code).strip()
    deadline = _parse_redeem_deadline(body.redeem_deadline)
    with get_session() as s:
        if not get_plan(s, body.plan_code):
            raise HTTPException(404, "套餐不存在")
        batch = RedemptionBatch(plan_code=body.plan_code, tool=tool, period=body.period,
                                count=n, redeem_deadline=deadline, note=body.note,
                                created_by=admin.id)
        s.add(batch); s.commit(); s.refresh(batch)
        codes = []
        for _ in range(n):
            c = gen_redemption_code(s)
            s.add(RedemptionCode(code=c, plan_code=body.plan_code, tool=tool,
                                 period=body.period, redeem_deadline=deadline,
                                 batch_id=batch.id, note=body.note))
            codes.append(c)
        s.commit()
    return {"batch_id": batch.id, "count": n, "plan_code": body.plan_code,
            "period": body.period, "codes": codes}


@app.get("/api/admin/redemption")
def admin_redemption_list(admin: User = Depends(require_admin),
                          batch_id: Optional[int] = None, status: str = "", limit: int = 200):
    """查询兑换码：可按批次/状态过滤，返回明细 + 已用/未用/停用统计。"""
    with get_session() as s:
        q = select(RedemptionCode)
        if batch_id:
            q = q.where(RedemptionCode.batch_id == batch_id)
        if status:
            q = q.where(RedemptionCode.status == status)
        rows = s.exec(q.order_by(RedemptionCode.id.desc()).limit(min(limit, 1000))).all()

        def cnt(st: str) -> int:
            base = select(func.count(RedemptionCode.id)).where(RedemptionCode.status == st)
            if batch_id:
                base = base.where(RedemptionCode.batch_id == batch_id)
            return int(s.exec(base).one())
        stats = {"unused": cnt("unused"), "used": cnt("used"), "disabled": cnt("disabled")}
        out = [{"code": r.code, "plan_code": r.plan_code, "tool": r.tool, "period": r.period,
                "status": r.status, "used_by": r.used_by,
                "used_at": str(r.used_at) if r.used_at else None,
                "redeem_deadline": str(r.redeem_deadline) if r.redeem_deadline else None,
                "batch_id": r.batch_id, "note": r.note, "created_at": str(r.created_at)}
               for r in rows]
    return {"rows": out, "stats": stats}


@app.post("/api/admin/redemption/{code}/disable")
def admin_redemption_disable(code: str, admin: User = Depends(require_admin)):
    """停用一个未使用的兑换码（已使用的不可停用）。"""
    code = (code or "").strip().upper()
    with get_session() as s:
        rc = s.exec(select(RedemptionCode).where(RedemptionCode.code == code)).first()
        if not rc:
            raise HTTPException(404, "兑换码不存在")
        if rc.status == "used":
            raise HTTPException(409, "兑换码已被使用，不能停用")
        rc.status = "disabled"
        s.add(rc); s.commit()
    return {"message": translate("已停用"), "code": code}


# ---------- 开放平台：API Key 管理 ----------
# 三档口径（2026-09-26）：游客看文档；列出与吊销自己的密钥只需登录（会员过期后也能清理旧密钥），
# 新建密钥与外部调用要会员有效；视频号接口在开放平台同样对会员有效（VIP／SVIP）放行（2026-10-02）。
@app.get("/api/apikeys")
def apikeys_list(user: User = Depends(get_current_user)):
    with get_session() as s:
        rows = s.exec(select(ApiKey).where(ApiKey.user_id == user.id)
                      .order_by(ApiKey.id.desc())).all()
        return {"rows": [{"id": k.id, "name": k.name, "key": k.key, "secret": k.secret,
                          "enabled": k.enabled, "calls": k.calls,
                          "created_at": str(k.created_at),
                          "last_used_at": str(k.last_used_at) if k.last_used_at else None}
                         for k in rows]}


@app.post("/api/apikeys")
def apikeys_create(body: ApiKeyIn, user: User = Depends(require_openapi_user)):
    key, secret = gen_api_credentials()
    with get_session() as s:
        ak = ApiKey(user_id=user.id, key=key, secret=secret, name=body.name or translate("默认密钥"))
        s.add(ak); s.commit(); s.refresh(ak)
        return {"id": ak.id, "name": ak.name, "key": ak.key, "secret": ak.secret,
                "enabled": ak.enabled, "created_at": str(ak.created_at)}


@app.delete("/api/apikeys/{key_id}")
def apikeys_delete(key_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        ak = s.get(ApiKey, key_id)
        if not ak or ak.user_id != user.id:
            raise HTTPException(404, "密钥不存在")
        s.delete(ak); s.commit()
    return {"ok": True}


# ---------- 开放平台：对外解析接口（API Key 鉴权，消耗同一工具配额） ----------
@app.get("/openapi/v1/tools")
def openapi_tools(user: User = Depends(require_openapi_apiuser)):
    """列出可调用的工具及当前配额（便于接入方自检）。

    会员有效（VIP／SVIP）的 Key 会多列出视频号（video-download）——与 /openapi/v1/{tool}/resolve
    的放行口径一致，不再出现「列表里没有但直接调能通」的错位。
    """
    with get_session() as s:
        rows = []
        for t in registry.list_tools(level=billing.user_level(s, user), client="openapi"):
            # hosts：接入方（含公开模板装出的 skill）按服务端下发的域名识别平台，受限工具只发给有权限的 Key
            item = {"id": t["id"], "name": t["name"], "billing_mode": t.get("billing_mode"),
                    "hosts": registry.tool_hosts(t["id"])}
            if t.get("billing_mode") == "subscription":
                item["entitlement"] = billing.entitlement_view(s, user.id, t["id"])
            rows.append(item)
    return translate_metadata({"tools": rows})


@app.get("/openapi/v1/skill")
def openapi_skill_package(request: Request, user: User = Depends(require_openapi_apiuser)):
    """「使用技能」：AI 助手按复制的提示词，用这对 AK/SK 下载已写好 credentials.env 的 skill 包。

    与其他开放接口同一门禁（凭证有效 + 会员有效）；视频号参考按服务端开放平台口径判定后才打进去，
    所以下载地址走鉴权接口而不是 OSS 公开模板。
    """
    with get_session() as s:
        tool_ids = {t["id"] for t in registry.list_tools(level=billing.user_level(s, user),
                                                         client="openapi")}
    try:
        data = openapi_skill.build_skill_zip(
            base_url=store.get_str("site_domain", settings.site_domain).rstrip("/"),
            api_key=request.headers["x-api-key"], api_secret=request.headers["x-api-secret"],
            include_restricted="video-download" in tool_ids)
    except openapi_skill.SkillTemplateMissing as e:
        logging.getLogger("openapi").warning("技能包模板不可用：%s", e)
        raise HTTPException(503, "技能包暂未上架，请稍后再试")
    return Response(data, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="{openapi_skill.ZIP_NAME}"',
        "Cache-Control": "no-store",
    })


# 开放平台批量：一次请求最多处理多少条链接（与网页端一致）。
OPENAPI_MAX_BATCH = 20


def _collect_urls(body) -> list[str]:
    """从请求体收集待处理链接：优先用 urls（批量），否则回落到单条 url；去空、去重、限量。"""
    raw = list(body.urls) if getattr(body, "urls", None) else (
        [body.url] if getattr(body, "url", "") else [])
    seen: set[str] = set()
    out: list[str] = []
    for u in raw:
        u = (u or "").strip()
        if u and u not in seen:
            seen.add(u)
            out.append(u)
        if len(out) >= OPENAPI_MAX_BATCH:
            break
    return out


def _openapi_download_url(result: dict) -> dict:
    """给导出结果补上开放平台专用的下载直链（API Key 头鉴权下载）。"""
    name = result["download"].split("/")[-1].replace(".mp4", "")
    domain = store.get_str("site_domain", settings.site_domain).rstrip("/")
    result["download_url"] = f"{domain}/openapi/v1/download/{name}.mp4"
    return result


@app.post("/openapi/v1/{tool_id}/resolve")
async def openapi_resolve(tool_id: str, body: ResolveIn, user: User = Depends(require_openapi_apiuser)):
    """解析并导出，返回直链下载地址（消耗该用户在此工具的配额/余额）。

    支持批量：body 传 `urls: [...]` 时逐条解析，返回 `{results: [...]}`（每项含 ok/error，
    互不影响）；传单条 `url` 时保持原返回结构，兼容旧调用。
    """
    urls = _collect_urls(body)
    if not urls:
        raise HTTPException(400, "请提供 url 或 urls")
    # 单条且未用 urls 字段 → 保持原返回结构（兼容旧调用）
    if body.urls is None and len(urls) == 1:
        return _openapi_download_url(
            await _run_tool_export(user.id, tool_id, urls[0], "openapi", "openapi"))
    results = []
    for u in urls:
        try:
            r = _openapi_download_url(
                await _run_tool_export(user.id, tool_id, u, "openapi", "openapi"))
            results.append({"url": u, "ok": True, **r})
        except HTTPException as e:
            results.append({"url": u, "ok": False, "error": str(translate_detail(e.detail))})
        except Exception as e:  # noqa: BLE001
            results.append({"url": u, "ok": False, "error": translate(str(e))})
    return {"results": results}


# 视频号互动指标的字段名：用正则而不是穷举别名。
#
# 起因：finder-preview 的 get_feed_info 实际返回的是 `likeCountFmt` / `favCountFmt` /
# `forwardCountFmt` / `commentCountFmt`（Fmt = 已格式化，值可能是 "738" 也可能是 "1.2万"），
# 穷举别名表漏了 Fmt 后缀就整列为空。正则一次覆盖 Count/Num/Cnt × 有无 Fmt，
# 以后再冒出 `likeCountText` 之类也只需加一个后缀分支。
_SPH_SUFFIX = r"_?(count|num|cnt)(_?fmt)?$"
_SPH_METRIC_PATTERNS = [
    ("like_count", re.compile(r"(?i)^(like|liked|praise|recommend|digg|real_?like)" + _SPH_SUFFIX)),
    ("fav_count", re.compile(r"(?i)^(fav|favou?rite|collect|collection)" + _SPH_SUFFIX)),
    ("forward_count", re.compile(r"(?i)^(forward|share|transmit|retweet)" + _SPH_SUFFIX)),
    ("comment_count", re.compile(r"(?i)^(comments?)" + _SPH_SUFFIX)),
    ("read_count", re.compile(r"(?i)^(read|play|view|watch|expose)" + _SPH_SUFFIX)),
]
# feed id 是十进制 uint64（实测 19~20 位），放宽到 16~22 位容错
_SPH_ID_RE = re.compile(r"^\d{16,22}$")
_SPH_ID_KEYS = ("id", "objectId", "object_id", "feedId", "feed_id", "exportId")
_SPH_FEED_HINTS = ("objectDesc", "desc", "description", "media", "nickname", "contact",
                   "createtime", "createTime", "coverUrl", "objectNonceId")


def _sph_metrics(raw) -> dict:
    """全树按正则摘指标。取不到的一律 None（NULL），**绝不填 0**。

    同一指标若既有原始数值（likeCount）又有格式化串（likeCountFmt），取前者 ——
    Fmt 值可能被压成 "1.2万"，`_to_int` 还原成 12000 会丢精度。
    """
    from app.resolve.json_values import to_nonnegative_int as _to_int, walk_objects as _walk
    best: dict = {}          # field -> (优先级, 值)
    for node in _walk(raw):
        for k, v in node.items():
            for field, pat in _SPH_METRIC_PATTERNS:
                if not pat.match(k):
                    continue
                n = _to_int(v)
                if n is None:
                    break
                pri = 0 if k.lower().endswith("fmt") else 1
                if field not in best or pri > best[field][0]:
                    best[field] = (pri, n)
                break
    return {f: (best[f][1] if f in best else None) for f, _ in _SPH_METRIC_PATTERNS}


def _sph_object_id(raw) -> str:
    """全树找 feed id：长十进制数 + 所在对象长得像作品（避免捞到别的长数字）。"""
    from app.resolve.json_values import walk_objects as _walk
    for node in _walk(raw):
        for k in _SPH_ID_KEYS:
            v = node.get(k)
            if v is None or isinstance(v, bool):
                continue
            s = str(int(v)) if isinstance(v, (int, float)) else str(v)
            if _SPH_ID_RE.match(s) and any(h in node for h in _SPH_FEED_HINTS):
                return s
    return ""


@app.post("/openapi/v1/{tool_id}/feedinfo")
async def openapi_feedinfo(tool_id: str, body: ResolveIn, debug: int = 0,
                           user: User = Depends(require_openapi_apiuser)):
    """只取作品元数据 + 互动指标：**不下载、不落盘、不计费**。

    为什么单独开一个：`/resolve` 会真的把视频下下来并按次计费，而「隔天再看一次点赞涨了多少」
    这种增量统计只需要读几个计数，不该为此重导一遍视频。所以这里只跑解析（元宝换 token →
    channels get_feed_info），把 `raw` 里的计数摘出来就返回。

    口径：工具门禁与 `/resolve` 一致（视频号对会员有效的 VIP／SVIP 放行），但不走 `_check_billing`
    也不 `consume` —— 它不产生存储与下载成本。若日后要限流/计费，在此处补一道即可。

    元宝 cookie 与解析实现全部留在服务端，调用方只拿结果。
    """
    _validate_tool(tool_id, allow_disabled=_allow_disabled_for(user, tool_id, "openapi"))
    url = (body.url or "").strip() or ((body.urls or [""])[0] or "").strip()
    if not url:
        raise HTTPException(400, "请提供 url")
    resolver = registry.get_resolver(tool_id)
    try:
        v = await resolver(url)
    except CookieExpired as e:
        raise HTTPException(503, f"服务不可用（cookie 失效）: {e}")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"解析失败: {e}")

    from app.resolve.json_values import to_nonnegative_int as _to_int
    raw = v.raw or {}
    fi = ((raw.get("data") or {}).get("feedInfo") or {}) if isinstance(raw, dict) else {}
    ct = _to_int(fi.get("createtime") or fi.get("createTime") or fi.get("create_time"))
    if ct and ct > 1_000_000_000_000:      # 毫秒 → 秒
        ct //= 1000
    out = {
        "tool": tool_id,
        "object_id": _sph_object_id(raw),
        "export_id": v.export_id,
        "title": v.title,
        "nickname": v.nickname,
        "cover": v.cover,
        "create_time": ct,
        # 平台没返回的指标一律 None（NULL），绝不填 0 —— 0 和「没采到」在做增量时是两回事
        "metrics": _sph_metrics(raw),
    }
    if debug:
        # 排查用：把上游原始报文原样带回（截断防止巨大响应）。指标全空时靠它判断
        # 到底是「接口没给」还是「字段名没对上」。
        import json as _json
        text = _json.dumps(raw, ensure_ascii=False)
        out["raw_truncated"] = len(text) > 400_000
        out["raw"] = _json.loads(text) if not out["raw_truncated"] else text[:400_000]
        out["raw_top_keys"] = sorted(fi.keys()) if isinstance(fi, dict) else []
        # 元宝那一跳的原始响应：resolver 只取了 4 个字段，其余从没人看过。
        # 视频号的数字 feed id 若还有藏身之处，只可能在这里。仅 debug 时多发一次请求。
        if tool_id == "video-download":
            try:
                import httpx as _httpx
                from app.core.cookies import get_cookie as _get_cookie
                from app.resolve.resolver import parse_share_url as _parse
                async with _httpx.AsyncClient(timeout=30, follow_redirects=True,
                                              trust_env=False) as _c:
                    out["parse_raw"] = await _parse(_c, url, _get_cookie("yuanbao"))
            except Exception as e:  # noqa: BLE001
                out["parse_raw_error"] = str(e)
    # 实现版本标记：线上到底跑的哪份代码，一调即知，不用再靠时间戳比对
    out["metrics_impl"] = "regex-v2+parse-raw"
    return out


@app.get("/openapi/v1/download/{name}.mp4")
def openapi_download(name: str, user: User = Depends(require_openapi_apiuser)):
    if not re.fullmatch(r"[0-9a-f]{16}", name):
        raise HTTPException(400, "非法文件名")
    _require_cached_download_access(name, user.id, "openapi")
    p = settings.storage_dir / f"{name}.mp4"
    if not p.exists():
        raise HTTPException(404, "成品不存在或已清理")
    return FileResponse(p, media_type="video/mp4", filename=f"{name}.mp4")


class OpenapiTranscribeIn(BaseModel):
    url: str = ""                        # 单条视频地址（兼容旧调用）
    urls: Optional[list[str]] = None     # 批量：传多个视频地址，返回 {results:[...]}
    # 视频地址：本平台下载直链（resolve 返回的 download_url）或任意公网视频直链


async def _download_media_to_temp(url: str) -> Path:
    """把外部视频直链流式下到一次性临时文件（仅供提取文本，用后即删）。"""
    import tempfile
    import httpx
    ua = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")
    dest = Path(tempfile.gettempdir()) / f"oapi_asr_{secrets.token_hex(8)}.mp4"
    data = bytearray()
    async with httpx.AsyncClient(timeout=settings.download_timeout,
                                 follow_redirects=True, trust_env=False) as c:
        async with c.stream("GET", url, headers={"User-Agent": ua, "Range": "bytes=0-"}) as r:
            r.raise_for_status()
            async for chunk in r.aiter_bytes(1 << 16):
                data += chunk
    dest.write_bytes(bytes(data))
    return dest


async def _transcribe_one(url: str, user_id: int | None = None) -> str:
    """转写单个视频地址为文案：命中本平台下载直链复用本地成品，否则下临时文件后 ASR。

    抛 HTTPException / 其它异常由调用方按单条/批量语义处理。
    """
    from app.tools.video_rewrite import asr
    # 命中本平台下载直链 → 直接用本地成品文件；否则按公网直链下载到临时文件
    local = None
    m = re.search(r"/download/([0-9a-f]{16})\.mp4", url)
    if m:
        _require_cached_download_access(m.group(1), user_id, "openapi")  # 只被开放平台转写调用
        p = settings.storage_dir / f"{m.group(1)}.mp4"
        if p.exists():
            local = p
    tmp = None
    try:
        path = local if local is not None else (tmp := await _download_media_to_temp(url))
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(asr.EXECUTOR, asr.transcribe_file, str(path), None)
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


@app.post("/openapi/v1/transcribe")
async def openapi_transcribe(body: OpenapiTranscribeIn,
                             user: User = Depends(require_openapi_apiuser)):
    """开放平台·提取文本：给视频地址，服务器转写其语音为文案并返回（只出文本，不做下载）。

    与「下载接口」互补：先调 `/openapi/v1/{tool}/resolve` 拿到 download_url，再把它传入本接口取文案；
    也可直接传任意公网视频直链。命中本平台下载直链时复用本地成品，免二次下载。
    支持批量：body 传 `urls: [...]` 时逐条转写，返回 `{results: [...]}`（每项含 ok/error）；
    传单条 `url` 时返回 `{url, text, chars}`，兼容旧调用。
    """
    from app.tools.video_rewrite import asr
    ok, reason = asr.available()
    if not ok:
        raise HTTPException(503, reason)
    urls = _collect_urls(body)
    if not urls:
        raise HTTPException(400, "请提供 url 或 urls")
    # 单条且未用 urls 字段 → 保持原返回结构（兼容旧调用）
    if body.urls is None and len(urls) == 1:
        u = urls[0]
        try:
            text = await _transcribe_one(u, user.id)
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, f"提取文本失败: {e}")
        return {"url": u, "text": text, "chars": len(text)}
    results = []
    for u in urls:
        try:
            text = await _transcribe_one(u, user.id)
            results.append({"url": u, "ok": True, "text": text, "chars": len(text)})
        except HTTPException as e:
            results.append({"url": u, "ok": False, "error": str(translate_detail(e.detail))})
        except Exception as e:  # noqa: BLE001
            results.append({"url": u, "ok": False, "error": translate(str(e))})
    return {"results": results}


# ---------- 下载（token 走 query，便于浏览器直接下载） ----------
@app.get("/download/{name}.mp4")
def download(name: str, token: str = Query(...)):
    # token 有两种：登录会话 token，或免登录游客的 guest token（小程序免费开放后
    # 游客也会拿到 /download/xxx.mp4 直链）。没配 OSS 公网域名的部署只有这一条路。
    uid = _uid_from_token(token)
    if not uid and not guest_store.resolve(token):
        raise HTTPException(401, "未授权")
    if not re.fullmatch(r"[0-9a-f]{16}", name):
        raise HTTPException(400, "非法文件名")
    _require_cached_download_access(name, uid)
    p = settings.storage_dir / f"{name}.mp4"
    if not p.exists():
        raise HTTPException(404, "成品不存在或已清理")
    return FileResponse(p, media_type="video/mp4", filename=f"{name}.mp4")


# ---------- 管理员 ----------
def _admin_users_date(raw: str, field: str) -> str:
    """校验 YYYY-MM-DD。格式错就 422 —— 静默当没填会让管理员以为「筛出来就是没有」。"""
    v = (raw or "").strip()
    if not v:
        return ""
    try:
        datetime.strptime(v, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(422, f"{field} 需为 YYYY-MM-DD 格式") from None
    return v


def _active_all_vip_ids(s):
    """「持有效全平台VIP」的 user_id 子查询。

    口径与 billing._active_all 对齐：tool='all' + plan_code='all' + 未过期，且 all 档位本身
    是不限次数的。**用 expire_at 判定而不是 status/plan_code 的落库值** —— 过期回落 free 是
    惰性的（用户下次访问才写回），只看落库值会把一批早就过期的账号仍算成 VIP。

    all 档位不存在或不是无限档时返回 None，调用方据此按「没有任何人是 VIP」处理。
    """
    plan_all = get_plan(s, "all")
    if not plan_all or not (plan_all.is_unlimited or plan_all.monthly_quota < 0):
        return None
    return select(Entitlement.user_id).where(
        Entitlement.tool == "all",
        Entitlement.plan_code == "all",
        Entitlement.expire_at.is_not(None),
        Entitlement.expire_at > datetime.utcnow(),
    )


@app.get("/api/admin/users")
def admin_users(q: str = Query("", description="用户名模糊搜索"),
                level: str = Query("", description="身份：guest / vip / svip，空=不限"),
                start: str = Query("", description="注册开始日期 YYYY-MM-DD（含当天）"),
                end: str = Query("", description="注册结束日期 YYYY-MM-DD（含当天）"),
                page: int = Query(1, ge=1),
                page_size: int = Query(20, ge=1, le=100),
                admin: User = Depends(require_admin)):
    """用户列表：按用户名 / 身份 / 注册时间筛选，分页返回。

    筛选与分页都在 SQL 里做（原来是一次性 `select(User)` 全量返回，用户上万后
    页面和接口都会被拖垮）。身份筛选没法直接读某个字段 —— `billing.user_level` 是
    「管理员恒 svip；否则看是否持有效全平台VIP，再看 is_svip」这套组合判断，
    所以这里用等价的 SQL 条件复刻一遍；每页的 `level` 字段仍由 `billing.user_level`
    权威计算（只有 ≤100 行，够便宜），保证展示值和门禁口径不会漂移。
    """
    start = _admin_users_date(start, "注册开始时间")
    end = _admin_users_date(end, "注册结束时间")
    if start and end and start > end:
        raise HTTPException(422, "注册开始时间不能晚于结束时间")

    with get_session() as s:
        stmt = select(User)
        kw = (q or "").strip()
        if kw:
            # LIKE 通配符要转义，否则用户名里搜 "%" 会变成「匹配所有」
            esc = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            stmt = stmt.where(User.username.like(f"%{esc}%", escape="\\"))
        if start:
            stmt = stmt.where(func.date(User.created_at) >= start)
        if end:
            stmt = stmt.where(func.date(User.created_at) <= end)

        lv = (level or "").strip()
        if lv in ("guest", "vip", "svip"):
            vip_ids = _active_all_vip_ids(s)
            if lv == "guest":
                # 非管理员 且 没有有效会员（含"开了 SVIP 但会员已过期"，与 user_level 一致）
                stmt = stmt.where(User.is_admin == False)  # noqa: E712
                if vip_ids is not None:
                    stmt = stmt.where(User.id.not_in(vip_ids))
            elif lv == "vip":
                if vip_ids is None:
                    stmt = stmt.where(sql_false())   # all 档位不可用 → 没有人是 VIP
                else:
                    stmt = stmt.where(User.is_admin == False,      # noqa: E712
                                      User.is_svip == False,       # noqa: E712
                                      User.id.in_(vip_ids))
            else:  # svip：管理员恒 svip；其余需 会员有效 + is_svip 已开
                cond = (User.is_admin == True)                     # noqa: E712
                if vip_ids is not None:
                    cond = or_(cond, and_(User.is_svip == True,    # noqa: E712
                                          User.id.in_(vip_ids)))
                stmt = stmt.where(cond)
        elif lv:
            raise HTTPException(422, "身份只能是 guest / vip / svip")

        total = s.exec(select(func.count()).select_from(stmt.subquery())).one()
        total = int(total if not isinstance(total, tuple) else total[0])
        # 倒序：最新注册的排最前。带上 id 作次序键 —— created_at 同秒的账号（脚本批量导入、
        # 同一秒多个注册）只按时间排的话次序不稳定，翻页会出现重复或漏行。
        rows = s.exec(stmt.order_by(User.created_at.desc(), User.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
        # 锁定态一次查完本页，别每行查一次
        locks = user_lock.locks_by_user(s, [u.id for u in rows])
        out = []
        for u in rows:
            ent = billing.active_membership(s, u.id)
            lk = locks.get(u.id)
            out.append({"id": u.id, "username": u.username, "balance": u.balance,
                        "commission_balance": u.commission_balance,
                        "is_admin": u.is_admin,
                        "is_svip": bool(getattr(u, "is_svip", False)),
                        "level": billing.user_level(s, u),          # guest / vip / svip
                        "is_member": ent is not None or u.is_admin,  # 会员是否有效
                        "member_expire": ent.expire_at.isoformat() if ent and ent.expire_at else None,
                        "is_locked": lk is not None,
                        "lock_reason": lk.reason if lk else "",
                        "lock_at": str(lk.created_at) if lk else "",
                        "lock_by": lk.created_by_name if lk else "",
                        # 锁定时清掉的两个口袋，解锁时可一键还原，前端在确认框里直接显示
                        "lock_cleared": round((lk.balance_cleared + lk.commission_cleared), 2) if lk else 0.0,
                        "created_at": str(u.created_at)})
        return {"rows": out, "total": total, "page": page, "page_size": page_size}


def _by_day(pairs):
    """把 `(DATE(created_at), 值)` 的分组结果按 'YYYY-MM-DD' 建索引。

    MySQL 驱动（pymysql/mysqldb）把 DATE() 回成 datetime.date，而 func.date() 在 SQLAlchemy 里是
    NullType、不会再做转换，所以直接用 ISO 字符串去 get 会全部落空——看板"每日"那几列于是恒为 0，
    而同页顶部的卡片（WHERE DATE(...)='2026-08-17'，字符串由 MySQL 端转型）却是对的。
    """
    return {str(d)[:10]: v for d, v in pairs}


@app.get("/api/admin/stats/overview")
def stats_overview(admin: User = Depends(require_admin)):
    from datetime import date
    today = date.today().isoformat()
    with get_session() as s:
        def scalar(stmt): return s.exec(stmt).one()
        total_users = scalar(select(func.count(User.id)))
        total_income = scalar(select(func.coalesce(func.sum(RechargeRecord.amount), 0.0)))
        total_exports = scalar(select(func.count(UsageRecord.id)).where(UsageRecord.status == "success"))
        today_users = scalar(select(func.count(User.id)).where(func.date(User.created_at) == today))
        today_income = scalar(select(func.coalesce(func.sum(RechargeRecord.amount), 0.0))
                              .where(func.date(RechargeRecord.created_at) == today))
        today_exports = scalar(select(func.count(UsageRecord.id))
                               .where(UsageRecord.status == "success",
                                      func.date(UsageRecord.created_at) == today))
    return {"total_users": int(total_users), "total_income": round(float(total_income), 2),
            "total_exports": int(total_exports), "today_users": int(today_users),
            "today_income": round(float(today_income), 2), "today_exports": int(today_exports)}


@app.get("/api/admin/stats/daily")
def stats_daily(days: int = 14, admin: User = Depends(require_admin)):
    from datetime import date, timedelta
    days = max(1, min(days, 90))
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    with get_session() as s:
        inc = _by_day(s.exec(select(func.date(RechargeRecord.created_at), func.sum(RechargeRecord.amount))
                             .where(func.date(RechargeRecord.created_at) >= start)
                             .group_by(func.date(RechargeRecord.created_at))).all())
        reg = _by_day(s.exec(select(func.date(User.created_at), func.count(User.id))
                             .where(func.date(User.created_at) >= start)
                             .group_by(func.date(User.created_at))).all())
        exp = _by_day(s.exec(select(func.date(UsageRecord.created_at), func.count(UsageRecord.id))
                             .where(UsageRecord.status == "success", func.date(UsageRecord.created_at) >= start)
                             .group_by(func.date(UsageRecord.created_at))).all())
    rows = []
    for i in range(days):
        d = (date.today() - timedelta(days=days - 1 - i)).isoformat()
        rows.append({"date": d, "income": round(float(inc.get(d, 0) or 0), 2),
                     "new_users": int(reg.get(d, 0) or 0), "exports": int(exp.get(d, 0) or 0)})
    return {"rows": rows}


@app.post("/api/admin/recharge")
def admin_recharge(body: AdminRechargeIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        u = s.get(User, body.user_id)
        if not u:
            raise HTTPException(404, "用户不存在")
        u.balance = round(u.balance + body.amount, 2)
        s.add(u)
        s.add(RechargeRecord(user_id=u.id, amount=body.amount, method="admin",
                             note=body.note or f"管理员充值 by {admin.username}"))
        _pay_commission(s, u, body.amount)
        s.commit(); s.refresh(u)
        return {"user_id": u.id, "balance": round(u.balance, 2)}


@app.post("/api/admin/users/{user_id}/password")
def admin_set_password(user_id: int, body: AdminPasswordIn, admin: User = Depends(require_admin)):
    """管理员重置指定用户密码。会使该用户当前登录失效（改自己的除外，避免把自己踢下线）。"""
    pw = (body.password or "").strip()
    if len(pw) < 6:
        raise HTTPException(422, "密码至少 6 位")
    with get_session() as s:
        u = s.get(User, user_id)
        if not u:
            raise HTTPException(404, "用户不存在")
        ph, salt = hash_password(pw)
        u.password_hash, u.salt = ph, salt
        s.add(u); s.commit()
        kick = (u.id != admin.id)   # 改自己的除外，避免把自己踢下线
        uid, uname = u.id, u.username
    if kick:
        session_store.revoke_user(uid)   # 强制该用户用新密码重新登录
    return {"ok": True, "user_id": uid, "username": uname}


@app.post("/api/admin/users/{user_id}/svip")
def admin_set_svip(user_id: int, body: AdminDownloadIn, admin: User = Depends(require_admin)):
    """管理员逐个开启/关闭用户的 SVIP。

    SVIP（会员有效时）= 可一键下载 + 可用开放平台。关闭后该用户仅能提取文本、其 API 凭证不可再调用。
    注意：SVIP 权限需「会员有效」才实际生效；会员过期即等同游客（前端『身份』列会提示）。
    """
    with get_session() as s:
        u = s.get(User, user_id)
        if not u:
            raise HTTPException(404, "用户不存在")
        u.is_svip = bool(body.allow)
        s.add(u); s.commit()
        return {"ok": True, "user_id": u.id, "is_svip": u.is_svip}


# ---------- 管理员：账号锁定（封号 + 余额清零 + 审计流水） ----------
@app.post("/api/admin/users/{user_id}/lock")
def admin_lock_user(user_id: int, body: AdminLockIn, admin: User = Depends(require_admin)):
    """锁定账号：余额清零 + 踢下线 + 落一条审计流水。

    锁定后该账号登录不了、已登录的会话当场作废、名下 API 凭证一并失效
    （判定都在 app/core/auth.py，见 user_lock.LOCKED_DETAIL）。

    「清零」不是把钱销毁：金额快照写进 UserLock（解锁可一键还原）和 UserLockLog
    （永久流水）。以后用户找上门，查 /api/admin/user-locks/logs 就知道谁在什么时候、
    因为什么锁的，当时账上多少钱。
    """
    reason = (body.reason or "").strip()
    if not reason:
        raise HTTPException(422, "请填写锁定原因（会记入审计日志）")
    if len(reason) > 500:
        raise HTTPException(422, "锁定原因最多 500 字")
    with get_session() as s:
        u = s.get(User, user_id)
        if not u:
            raise HTTPException(404, "用户不存在")
        if u.id == admin.id:
            raise HTTPException(422, "不能锁定自己")
        log = user_lock.lock_user(s, u, admin, reason)
        # 清零 + 建锁 + 写流水在同一个事务里提交：中途失败不能出现「钱没了但没记录」
        s.commit(); s.refresh(log)
        out = user_lock.log_out(log)
    # 提交成功后再踢下线：先踢再提交的话，事务回滚了人却已经被挤掉线
    session_store.revoke_user(user_id)
    return {"ok": True, "log": out}


@app.post("/api/admin/users/{user_id}/unlock")
def admin_unlock_user(user_id: int, body: AdminUnlockIn, admin: User = Depends(require_admin)):
    """解锁账号；`restore_balance=true` 时把锁定时清掉的两个口袋一并还回去。

    还款直接加回余额，不写 RechargeRecord —— 那是新充值的口径，退回冻结款不该
    重复给推荐人分佣、也不该进营收报表。还没还，流水里 `restored` 字段有记录。
    """
    reason = (body.reason or "").strip()
    if len(reason) > 500:
        raise HTTPException(422, "解锁原因最多 500 字")
    with get_session() as s:
        u = s.get(User, user_id)
        if not u:
            raise HTTPException(404, "用户不存在")
        log = user_lock.unlock_user(s, u, admin, reason, bool(body.restore_balance))
        s.commit(); s.refresh(log)
        return {"ok": True, "log": user_lock.log_out(log)}


@app.get("/api/admin/user-locks/logs")
def admin_lock_logs(user_id: int = Query(0, description="按用户 id 过滤，0=不限"),
                    q: str = Query("", description="用户名模糊搜索（锁定当时的用户名）"),
                    action: str = Query("", description="lock / unlock，空=不限"),
                    page: int = Query(1, ge=1),
                    page_size: int = Query(20, ge=1, le=100),
                    admin: User = Depends(require_admin)):
    """锁定/解锁审计流水，倒序分页。只读——这张表不提供任何修改或删除入口。"""
    act = (action or "").strip()
    if act and act not in ("lock", "unlock"):
        raise HTTPException(422, "action 只能是 lock / unlock")
    with get_session() as s:
        stmt = select(UserLockLog)
        if user_id:
            stmt = stmt.where(UserLockLog.user_id == user_id)
        kw = (q or "").strip()
        if kw:
            esc = kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            stmt = stmt.where(UserLockLog.username.like(f"%{esc}%", escape="\\"))
        if act:
            stmt = stmt.where(UserLockLog.action == act)
        total = s.exec(select(func.count()).select_from(stmt.subquery())).one()
        total = int(total if not isinstance(total, tuple) else total[0])
        rows = s.exec(stmt.order_by(UserLockLog.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
        return {"rows": [user_lock.log_out(r) for r in rows], "total": total,
                "page": page, "page_size": page_size}


# ---------- 管理员：充值记录（运营报表） ----------
@app.get("/api/admin/recharges")
def admin_recharges(admin: User = Depends(require_admin), limit: int = 100):
    with get_session() as s:
        rows = s.exec(select(RechargeRecord).order_by(RechargeRecord.id.desc())
                      .limit(min(limit, 500))).all()
        users = {u.id: u.username for u in s.exec(select(User)).all()}
        total = s.exec(select(func.coalesce(func.sum(RechargeRecord.amount), 0.0))).one()
        return {"total_amount": round(float(total), 2),
                "rows": [{"id": r.id, "username": users.get(r.user_id, ""),
                          "amount": r.amount, "method": r.method, "note": r.note,
                          "created_at": str(r.created_at)} for r in rows]}


# ---------- 问题反馈 ----------
class FeedbackIn(BaseModel):
    content: str
    contact: Optional[str] = ""
    app_version: Optional[str] = ""
    platform: Optional[str] = ""
    source: Optional[str] = "desktop"


@app.post("/api/feedback")
def submit_feedback(body: FeedbackIn, user: User = Depends(get_current_user)):
    content = (body.content or "").strip()
    if len(content) < 5:
        raise HTTPException(422, "反馈内容太短（至少 5 个字）")
    if len(content) > 4000:
        raise HTTPException(422, "反馈内容过长（最多 4000 字）")
    with get_session() as s:
        fb = Feedback(user_id=user.id, username=user.username, content=content,
                      contact=(body.contact or "").strip()[:128],
                      source=(body.source or "desktop")[:32],
                      app_version=(body.app_version or "")[:64],
                      platform=(body.platform or "")[:32])
        s.add(fb); s.commit(); s.refresh(fb)
        return {"id": fb.id, "ok": True}


class FeedbackUpdateIn(BaseModel):
    status: Optional[str] = None      # open / resolved
    admin_note: Optional[str] = None


@app.get("/api/admin/feedbacks")
def admin_feedbacks(admin: User = Depends(require_admin),
                    status: Optional[str] = None, limit: int = 200):
    with get_session() as s:
        stmt = select(Feedback).order_by(Feedback.id.desc())
        if status in ("open", "resolved"):
            stmt = stmt.where(Feedback.status == status)
        rows = s.exec(stmt.limit(min(limit, 1000))).all()
        open_count = s.exec(select(func.count(Feedback.id)).where(Feedback.status == "open")).one()
        return {"open_count": int(open_count),
                "rows": [{"id": f.id, "username": f.username, "content": f.content,
                          "contact": f.contact, "source": f.source, "app_version": f.app_version,
                          "platform": f.platform, "status": f.status, "admin_note": f.admin_note,
                          "created_at": str(f.created_at)} for f in rows]}


@app.put("/api/admin/feedbacks/{fid}")
def admin_feedback_update(fid: int, body: FeedbackUpdateIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        fb = s.get(Feedback, fid)
        if not fb:
            raise HTTPException(404, "反馈不存在")
        if body.status in ("open", "resolved"):
            fb.status = body.status
        if body.admin_note is not None:
            fb.admin_note = body.admin_note[:2000]
        s.add(fb); s.commit()
        return {"ok": True, "id": fid, "status": fb.status}


# ---------- 关于 / 帮助 内容（后台可维护） ----------
@app.get("/api/app/content/{slug}")
def get_app_content(slug: str):
    """公开：客户端拉取「关于/帮助」内容。"""
    with get_session() as s:
        c = s.exec(select(AppContent).where(AppContent.slug == slug)).first()
        if not c:
            raise HTTPException(404, "内容不存在")
        result = public_content(c.model_dump())
        if result is None:
            # Never publish restricted capability copy in either language.
            from app.core.db import DEFAULT_CONTENTS
            fallback = next((row for row in DEFAULT_CONTENTS if row["slug"] == slug), None)
            result = public_content(fallback) if fallback else None
        if result is None:
            raise HTTPException(404, "内容不存在")
        return {**result, "updated_at": str(c.updated_at)}


@app.get("/api/admin/contents")
def admin_contents(admin: User = Depends(require_admin)):
    with get_session() as s:
        rows = s.exec(select(AppContent).order_by(AppContent.slug)).all()
        return {"rows": [{"slug": c.slug, "title": c.title, "content": c.content,
                          "title_en": c.title_en, "content_en": c.content_en,
                          "updated_at": str(c.updated_at)} for c in rows]}


class ContentUpdateIn(BaseModel):
    title_en: Optional[str] = None
    content_en: Optional[str] = None
    title: Optional[str] = None
    content: Optional[str] = None


@app.put("/api/admin/content/{slug}")
def admin_content_update(slug: str, body: ContentUpdateIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        c = s.exec(select(AppContent).where(AppContent.slug == slug)).first()
        if not c:
            c = AppContent(slug=slug)   # 允许新建未知 slug
        if body.title is not None:
            c.title = body.title[:200]
        if body.content is not None:
            c.content = body.content
        if body.title_en is not None:
            c.title_en = body.title_en[:200]
        if body.content_en is not None:
            c.content_en = body.content_en
        c.updated_at = datetime.utcnow()
        s.add(c); s.commit()
        return {"ok": True, "slug": slug}


# ---------- 应用版本（桌面端升级；OSS 上传只在服务端） ----------
import json as _json


def _bump_version(ver: str) -> str:
    parts = (ver or "").strip().split(".")
    if not parts or not parts[-1].isdigit():
        return ver
    parts[-1] = str(int(parts[-1]) + 1)
    return ".".join(parts)


def _next_code_version(s, platform: str, channel: str) -> tuple[int, str]:
    rows = s.exec(select(AppVersion).where(
        AppVersion.platform == platform, AppVersion.channel == channel,
        AppVersion.is_deleted == False).order_by(AppVersion.version_code.desc())).all()  # noqa: E712
    max_code = rows[0].version_code if rows else 0
    next_code = int(max_code) + 1
    base_ver = rows[0].version if rows else ""
    next_ver = _bump_version(base_ver) if base_ver else f"0.0.{next_code}"
    return next_code, next_ver


# ── 固定对外文件名 ───────────────────────────────────────────────────────────
# ⚠️ Windows 一律走**历史行为**，本节新增逻辑只对 mac 生效：
#    Windows 客户端已对外发布，其固定名（strip_version 剥版本号）与「上传即覆盖固定副本」
#    的时机都不能动，否则已发出去的下载链接与用户预期会受影响。
#
# mac 侧的两条改进（仅 Apple Silicon）：
#   1. 固定名由 **platform 决定**，与上传时文件名无关——上传文件改名不会让官网链接 404；
#   2. 固定副本改在**上架**时写（见 _publish_stable），回退版本时会跟着回退成旧包。
# android 与 mac 同属「新逻辑」：固定名由 platform 决定、固定副本在上架时才写。
# 不跟 windows 的历史行为，是因为那套依赖「上传的文件名里带版本号」——
# strip_version() 剥不掉就会得到脏名字，而且回退版本时固定链接不会跟着回退。
_STABLE_BASENAME = {
    "mac-M": "xiats-toolkit_mac_apple-silicon",
    "android": "xiats-toolkit_android",
}

# ``mac-inter`` 可能仍存在于历史数据中，但不再属于可管理、可发布的平台。集中维护这份
# 白名单，避免列表、上传和发布接口各自判断后再次漂移。
SUPPORTED_APP_PLATFORMS = ("windows", "mac-M", "android")


def _is_supported_app_platform(platform: str) -> bool:
    return (platform or "") in SUPPORTED_APP_PLATFORMS


def _require_supported_app_platform(platform: str) -> None:
    if not _is_supported_app_platform(platform):
        raise HTTPException(422, "不支持的平台")


def _is_mac(platform: str) -> bool:
    return (platform or "") == "mac-M"


def _is_android(platform: str) -> bool:
    return (platform or "") == "android"


def _stable_at_publish(platform: str) -> bool:
    """固定名副本是否在「上架」时写（而不是上传时）。

    mac / android 走这条；windows 保持历史行为（上传即写），不动。
    """
    return _is_mac(platform) or _is_android(platform)


def _platform_dir(platform: str) -> str:
    """安装包在 OSS 里的子目录：mac 系同放 xiats/mac/，android 单独一个目录，其余归 win。"""
    if _is_mac(platform):
        return "mac"
    if _is_android(platform):
        return "android"
    return "win"


def _file_ext(name: str) -> str:
    base = (name or "").replace("\\", "/").split("/")[-1]
    i = base.rfind(".")
    return base[i:] if i > 0 else ""


def _stable_rel(platform: str, file_name: str) -> str:
    """该平台固定名的相对路径。

    mac-M 用登记的固定基名；其余（含 windows）沿用历史的「剥掉版本号」规则。
    """
    base = _STABLE_BASENAME.get(platform)
    name = (base + _file_ext(file_name)) if base else public_store.strip_version(file_name)
    return public_store.build_rel("xiats", _platform_dir(platform), name)


def _versioned_rel(v: AppVersion) -> str:
    """按 platform 推导的包路径（仅作兜底，权威来源见 _source_rel）。"""
    return public_store.build_rel("xiats", _platform_dir(v.platform), v.file_name)


def _source_rel(v: AppVersion) -> str:
    """该版本安装包的**真实**相对路径。

    优先从 download_url 反解——它记录了包实际落在哪里，是权威信息。
    不能按 platform 重算：包的落盘目录由 upload-local 收到的 Form 字段 platform 决定，
    而记录最终保存的 platform 是另一个独立输入（新建对话框默认 windows，管理员常在
    上传之后才改平台）。两者不一致时按 platform 重算会指向一个不存在的对象。
    反解不出（如手工填写的外链）再回退到按 platform 推导。
    """
    url = (v.download_url or "").strip()
    if url:
        try:
            prefix = public_store.public_url("")     # = {WXV_DOMAIN}/
        except Exception:                            # noqa: BLE001
            prefix = ""
        if prefix and url.startswith(prefix):
            rel = url[len(prefix):].split("?")[0].strip("/")
            if rel:
                return rel
    return _versioned_rel(v)


def _publish_stable(v: AppVersion) -> tuple[str, str]:
    """【mac / android】把该版本的安装包复制成**固定名**副本，返回 (固定直链, 错误提示)。

    对这两个平台而言「上架」是唯一改写固定名副本的时机——上架新版覆盖成新包，回退到旧版同样
    覆盖成旧包，所以官网的固定地址永远等于「当前上架的那一版」。

    **Windows 直接跳过**，返回 ("", "")：其固定副本仍沿用历史行为，在上传时就已写好
    （见 upload-local），上架/回退不碰文件。Windows 客户端已对外发布，此处不做任何改动。

    失败时**必须**把错误经第二个返回值交给调用方回给前端——只写日志的话，管理员看到的
    仍是「已保存」，而官网固定下载地址其实还停在上一版，无人会发现。
    """
    if not _stable_at_publish(v.platform):
        return "", ""
    if not (v.file_name or v.download_url):
        return "", "该版本没有安装包，未能生成官网固定下载地址"
    src = _source_rel(v)
    dst = _stable_rel(v.platform, v.file_name or src.split("/")[-1])
    try:
        if src == dst:                  # 上传的就是固定名，内容已在位，无需复制
            return public_store.public_url(dst), ""
        return public_store.copy_rel(src, dst)["url"], ""
    except Exception as e:              # noqa: BLE001
        logging.getLogger("app-version").warning(
            "生成固定名副本失败（%s → %s）：%s", src, dst, e)
        return "", (f"版本已上架，但官网固定下载地址生成失败：{e}。"
                    f"官网 Mac 下载链接仍指向上一版，请确认安装包已按所选平台上传后重新上架。")


def _version_out(v: AppVersion) -> dict:
    try:
        notes = _json.loads(v.release_notes) if v.release_notes else {}
    except Exception:  # noqa: BLE001
        notes = {"zh": v.release_notes or ""}
    return {"id": v.id, "channel": v.channel, "platform": v.platform,
            "version": v.version, "version_code": v.version_code,
            "file_name": v.file_name, "download_url": v.download_url,
            "sha256": v.sha256, "file_size": v.file_size,
            "release_notes": notes, "force_update": v.force_update, "is_active": v.is_active,
            "gmt_create": str(v.gmt_create), "gmt_modified": str(v.gmt_modified)}


class AppVersionIn(BaseModel):
    platform: str
    channel: str = "production"
    version: str = ""
    version_code: Optional[int] = None
    file_name: str = ""
    download_url: str = ""
    sha256: str = ""
    file_size: int = 0
    release_notes: Optional[dict] = None   # {en, zh, fr, ar}
    force_update: bool = False
    is_active: bool = False


@app.get("/api/app/version/check")
def app_version_check(platform: str, version_code: int = 0, channel: str = "production"):
    """公开：桌面端检查更新，返回该 platform+channel 的激活版本及是否需要更新。"""
    # 旧 Intel 客户端仍可能上报 mac-inter。将它视为无可用更新，绝不能回退或映射到
    # mac-M，否则会把无法运行的 ARM 安装包发给 Intel 机器。
    if not _is_supported_app_platform(platform):
        return {"has_update": False, "latest": None}
    with get_session() as s:
        v = s.exec(select(AppVersion).where(
            AppVersion.platform == platform, AppVersion.channel == channel,
            AppVersion.is_active == True, AppVersion.is_deleted == False  # noqa: E712
        ).order_by(AppVersion.version_code.desc())).first()
    if not v:
        return {"has_update": False, "latest": None}
    has_update = v.version_code > int(version_code or 0)
    return {"has_update": has_update,
            "force_update": bool(v.force_update and has_update),
            "latest": _version_out(v)}


@app.get("/api/admin/app-versions/next")
def admin_version_next(platform: str, channel: str = "production",
                       admin: User = Depends(require_admin)):
    _require_supported_app_platform(platform)
    with get_session() as s:
        code, ver = _next_code_version(s, platform, channel)
    return {"version_code": code, "version": ver}


@app.get("/api/admin/app-versions")
def admin_versions(admin: User = Depends(require_admin),
                   platform: Optional[str] = None, channel: Optional[str] = None):
    if platform:
        _require_supported_app_platform(platform)
    with get_session() as s:
        stmt = select(AppVersion).where(
            AppVersion.is_deleted == False,  # noqa: E712
            AppVersion.platform.in_(SUPPORTED_APP_PLATFORMS),
        )
        if platform:
            stmt = stmt.where(AppVersion.platform == platform)
        if channel:
            stmt = stmt.where(AppVersion.channel == channel)
        # 不再按平台分组：统一按更新时间倒序，最近改过的版本排最前（要看某个平台用上面的
        # platform 筛选）。带上 id 作次序键 —— gmt_modified 同秒的行（批量导入、脚本连发）
        # 只按时间排次序不稳定。
        rows = s.exec(stmt.order_by(AppVersion.gmt_modified.desc(),
                                    AppVersion.id.desc())).all()
        return {"rows": [_version_out(v) for v in rows]}


@app.post("/api/admin/app-versions")
def admin_version_create(body: AppVersionIn, admin: User = Depends(require_admin)):
    _require_supported_app_platform(body.platform)
    with get_session() as s:
        nc, nv = _next_code_version(s, body.platform, body.channel)
        code = nc if body.version_code is None else int(body.version_code)
        ver = body.version or nv
        v = AppVersion(
            platform=body.platform, channel=body.channel, version=ver, version_code=code,
            file_name=body.file_name, download_url=body.download_url, sha256=body.sha256,
            file_size=int(body.file_size or 0),
            release_notes=_json.dumps(body.release_notes or {}, ensure_ascii=False),
            force_update=bool(body.force_update))
        if body.is_active:
            for other in s.exec(select(AppVersion).where(
                    AppVersion.platform == body.platform, AppVersion.channel == body.channel,
                    AppVersion.is_active == True)).all():  # noqa: E712
                other.is_active = False; s.add(other)
            v.is_active = True
        s.add(v); s.commit(); s.refresh(v)
        stable_url, stable_warning = _publish_stable(v) if v.is_active else ("", "")
        return {"ok": True, "id": v.id, "stable_url": stable_url, "stable_warning": stable_warning}


@app.put("/api/admin/app-versions/{vid}")
def admin_version_update(vid: int, body: AppVersionIn, admin: User = Depends(require_admin)):
    _require_supported_app_platform(body.platform)
    with get_session() as s:
        v = s.get(AppVersion, vid)
        if not v or v.is_deleted:
            raise HTTPException(404, "版本不存在")
        # 先快照：下面要靠「改了什么」决定是否重刷固定副本、是否需要在新分组重做唯一激活。
        was_active = v.is_active
        old_platform, old_channel = v.platform, v.channel
        old_file, old_url = v.file_name, v.download_url
        v.platform = body.platform or v.platform
        v.channel = body.channel or v.channel
        if body.version:
            v.version = body.version
        if body.version_code is not None:
            v.version_code = int(body.version_code)
        v.file_name = body.file_name or v.file_name
        if body.download_url:
            v.download_url = body.download_url
        if body.sha256:
            v.sha256 = body.sha256
        if body.file_size:
            v.file_size = int(body.file_size)
        if body.release_notes is not None:
            v.release_notes = _json.dumps(body.release_notes, ensure_ascii=False)
        v.force_update = bool(body.force_update)
        # 本就激活、却被改到了另一个 platform/channel 分组 → 必须在**新分组**里重做
        # 「唯一激活」，否则新分组会同时存在两条 active（原有那条 + 本条），
        # /api/app/version/check 取 version_code 最大的一条，结果变得不可预期。
        moved = v.is_active and (v.platform != old_platform or v.channel != old_channel)
        if (body.is_active and not was_active) or moved:
            for other in s.exec(select(AppVersion).where(
                    AppVersion.platform == v.platform, AppVersion.channel == v.channel,
                    AppVersion.id != v.id,
                    AppVersion.is_active == True)).all():  # noqa: E712
                other.is_active = False; s.add(other)
            v.is_active = True
        elif not body.is_active:
            v.is_active = False
        v.gmt_modified = datetime.utcnow()
        s.add(v); s.commit(); s.refresh(v)
        # 只在「刚上架 / 换了分组 / 换了安装包」时才重刷固定副本。
        # 不能无条件重刷：save_bytes 在挂载盘上是「先删后写」，改一行更新说明就重写一次
        # 几百 MB 的线上固定包，会让官网下载地址在重写窗口内 404。
        need_publish = v.is_active and (
            not was_active or moved or v.file_name != old_file or v.download_url != old_url)
        stable_url, stable_warning = _publish_stable(v) if need_publish else ("", "")
        return {"ok": True, "id": vid, "stable_url": stable_url, "stable_warning": stable_warning}


@app.post("/api/admin/app-versions/{vid}/activate")
def admin_version_activate(vid: int, admin: User = Depends(require_admin)):
    with get_session() as s:
        v = s.get(AppVersion, vid)
        if not v or v.is_deleted:
            raise HTTPException(404, "版本不存在")
        _require_supported_app_platform(v.platform)
        for other in s.exec(select(AppVersion).where(
                AppVersion.platform == v.platform, AppVersion.channel == v.channel,
                AppVersion.is_active == True)).all():  # noqa: E712
            other.is_active = False; s.add(other)
        v.is_active = True
        v.gmt_modified = datetime.utcnow()
        s.add(v); s.commit(); s.refresh(v)
        # 上架 = 把这一版的包复制成固定名副本（回退到旧版走的也是这里，同样覆盖成旧包）。
        stable_url, stable_warning = _publish_stable(v)
        return {"ok": True, "stable_url": stable_url, "stable_warning": stable_warning}


@app.delete("/api/admin/app-versions/{vid}")
def admin_version_delete(vid: int, admin: User = Depends(require_admin)):
    with get_session() as s:
        v = s.get(AppVersion, vid)
        if not v:
            raise HTTPException(404, "版本不存在")
        _require_supported_app_platform(v.platform)
        v.is_deleted = True
        v.is_active = False
        v.gmt_modified = datetime.utcnow()
        s.add(v); s.commit()
        return {"ok": True}


@app.post("/api/admin/app-versions/upload")
async def admin_version_upload(file: UploadFile = File(...), admin: User = Depends(require_admin)):
    """安装包上传：服务端把文件保存到挂载目录 {WXV_DIR}/xiats/<文件名>，
    返回 download_url（{WXV_DOMAIN}/xiats/<文件名>）/ file_size / sha256 / file_name。"""
    data = await file.read()
    if not data:
        raise HTTPException(422, "空文件")
    fname = (file.filename or "app-setup").replace("\\", "/").split("/")[-1].strip() or "app-setup"
    try:
        res = public_store.save_bytes(data, "xiats", fname)
    except public_store.PublicDirNotConfigured as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"保存安装包失败：{e}")
    return {"file_name": res["rel"].split("/")[-1], "download_url": res["url"],
            "file_size": res["size"], "sha256": res["sha256"]}


@app.post("/api/admin/app-versions/upload-local")
async def admin_version_upload_local(
    file: UploadFile = File(...),
    platform: str = Form("windows"),
    admin: User = Depends(require_admin),
):
    """应用管理 · 安装包上传：保存到挂载目录 {WXV_DIR}/xiats/{win|mac}/<文件名>
    （如 xiats/win/xiats-toolkit_1.0.5_x64-setup.exe）。公网地址 = {WXV_DOMAIN}/<相对路径>。

    固定名副本的写入时机**按平台分两套**：
      · windows：上传时就另存一份去掉版本号的副本（历史行为，客户端已对外发布，不改动）；
      · mac-*  ：上传只落带版本号的包，固定名副本改由「上架」写（见 _publish_stable），
                 使官网 mac 固定地址始终等于当前上架的那一版，回退版本也会跟着回退。
    返回带版本直链 download_url、固定直链 stable_url，及 file_size / sha256 / file_name。
    （mac 的 stable_url 是**上架后**将生成的地址，此刻可能尚不存在。）"""
    _require_supported_app_platform(platform)
    data = await file.read()
    if not data:
        raise HTTPException(422, "空文件")
    plat = _platform_dir(platform)
    fname = (file.filename or "app-setup").replace("\\", "/").split("/")[-1].strip() or "app-setup"
    try:
        res = public_store.save_bytes(data, "xiats", plat, fname)
        if _stable_at_publish(platform):
            # mac / android：固定副本留给上架时写，这里只预告地址。
            stable_rel = _stable_rel(platform, fname)
            stable_name, stable_url = stable_rel.split("/")[-1], public_store.public_url(stable_rel)
        else:
            # windows：与改动前完全一致——上传即另存去版本号副本。
            stable_name = public_store.strip_version(fname)
            # 固定名与原名不同才需另存一份；相同则复用同一份，避免多余落盘。
            if stable_name and stable_name != fname:
                stable = public_store.save_bytes(data, "xiats", plat, stable_name)
            else:
                stable_name, stable = fname, res
            stable_url = stable["url"]
    except public_store.PublicDirNotConfigured as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"保存安装包失败：{e}")
    return {"file_name": fname, "download_url": res["url"],
            "file_size": res["size"], "sha256": res["sha256"],
            "stable_name": stable_name, "stable_url": stable_url}


# ---------- 管理员：套餐管理 ----------
@app.get("/api/admin/plans")
def admin_plans(admin: User = Depends(require_admin)):
    with get_session() as s:
        rows = s.exec(select(Plan).order_by(Plan.sort)).all()
        return {"rows": [{"id": p.id, "code": p.code, "name": p.name, "name_en": p.name_en,
                          "monthly_price": p.monthly_price, "monthly_quota": p.monthly_quota,
                          "is_unlimited": p.is_unlimited, "annual_discount": p.annual_discount,
                          "yearly_price": round(p.monthly_price * 12 * p.annual_discount, 2),
                          "sort": p.sort, "enabled": p.enabled} for p in rows]}


@app.put("/api/admin/plans/{code}")
def admin_plan_update(code: str, body: PlanUpdateIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        p = get_plan(s, code)
        if not p:
            raise HTTPException(404, "套餐不存在")
        for field in ("name", "name_en", "monthly_price", "monthly_quota", "is_unlimited",
                      "annual_discount", "sort", "enabled"):
            val = getattr(body, field)
            if val is not None:
                setattr(p, field, val)
        s.add(p); s.commit(); s.refresh(p)
        return {"ok": True, "code": p.code}


# ---------- 管理员：平台凭证维护 ----------
@app.get("/api/admin/cookies")
def admin_cookies(admin: User = Depends(require_admin)):
    with get_session() as s:
        rows = s.exec(select(PlatformCookie).order_by(PlatformCookie.id)).all()
        return {"rows": [{"id": c.id, "platform": c.platform, "name": c.name,
                          "cookie": c.cookie, "storage_state": c.storage_state,
                          "has_cookie": bool(c.cookie), "has_storage": bool(c.storage_state),
                          "enabled": c.enabled, "note": c.note,
                          "updated_at": str(c.updated_at)} for c in rows]}


@app.put("/api/admin/cookies/{platform}")
def admin_cookie_update(platform: str, body: CookieUpdateIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        c = s.exec(select(PlatformCookie).where(PlatformCookie.platform == platform)).first()
        if not c:
            c = PlatformCookie(platform=platform, name=platform)
        if body.storage_state:
            import json as _json
            try:
                _json.loads(body.storage_state)
            except Exception:  # noqa: BLE001
                raise HTTPException(422, "storage_state 不是合法 JSON")
        for field in ("name", "cookie", "storage_state", "enabled", "note"):
            val = getattr(body, field)
            if val is not None:
                setattr(c, field, val)
        c.updated_at = datetime.utcnow()
        s.add(c); s.commit()
        return {"ok": True, "platform": platform}


# ---------- 管理员：系统设置（配置进库，后台维护；敏感项加密、只写不回显） ----------
def _setting_display_value(d: dict) -> tuple[str, bool]:
    """返回 (展示值字符串, 是否已配置)。敏感项不回显明文，只回是否已配置。"""
    key = d["key"]
    if d["is_secret"] or key in secret_guard.POLICY["sensitive"]:
        return "", store.is_configured(key)   # 不解密，只判是否已配置
    v = store.get(key)
    if secret_guard.unsafe(str(v), nested=True):
        return "", bool(v)
    if d["type"] == "bool":
        s = "true" if v else "false"
    else:
        s = "" if v is None else str(v)
    return s, (s != "")


@app.get("/api/admin/settings")
def admin_settings(admin: User = Depends(require_admin)):
    groups: dict[str, list] = {}
    for d in SETTING_DEFS:
        value, configured = _setting_display_value(d)
        groups.setdefault(d["group"], []).append({
            "key": d["key"], "label": d["label"], "group": d["group"],
            "type": d["type"], "is_secret": d["is_secret"], "note": d["note"],
            # advanced=算法调参，前端二级 Tab 内默认折叠
            "advanced": bool(d.get("advanced")),
            "value": value, "configured": configured,
            # env_pinned=本实例被 WXV_ENV_PINNED_KEYS 钉在 .env 上：
            # 这里改了会入库，但**本实例读取时以 .env 为准**（多套部署共用一个库时用）。
            # 前端据此给个提示，免得运营改完不生效以为是 bug。
            "env_pinned": store.is_env_pinned(d["key"]),
        })
    rows = [{"group": g, "group_label": translate(g), "desc": GROUP_META.get(g, ""), "items": groups[g]}
            for g in GROUP_ORDER if g in groups]
    return translate_metadata({"rows": rows, "can_encrypt": crypto.can_encrypt()})


@app.put("/api/admin/settings")
def admin_settings_update(body: SettingsUpdateIn, admin: User = Depends(require_admin)):
    saved = []
    for it in body.items:
        d = DEF_BY_KEY.get(it.key)
        if not d:
            continue
        val = it.value or ""
        # 敏感项留空 = 不修改（前端看不到原值，留空即保持不变）
        if d["is_secret"] and val == "":
            continue
        if d["is_secret"] and not crypto.can_encrypt():
            raise HTTPException(400, "未配置 WXV_SECRET_KEY，无法保存敏感项（请先在 .env 设置主密钥后重启）")
        if not d["is_secret"] and secret_guard.unsafe(val, nested=True):
            raise HTTPException(400, "Invalid settings value")
        store.set_value(it.key, val)
        saved.append(it.key)
    return {"ok": True, "saved": saved}


# ---------- 管理员：运维面板（按顺序手动触发；含应用内每日调度的健康检查） ----------
@app.get("/api/admin/ops")
def admin_ops(admin: User = Depends(require_admin)):
    return {"actions": translate_metadata(ops_mod.OPS_ACTIONS), "recent": ops_mod.recent(20)}


@app.post("/api/admin/ops/{action}")
async def admin_ops_run(action: str, admin: User = Depends(require_admin)):
    if action not in {a["action"] for a in ops_mod.OPS_ACTIONS}:
        raise HTTPException(404, "未知运维动作")
    return await ops_mod.run_action(action, trigger="manual", operator=admin.username)


# ---------- 管理员：订阅列表 ----------
@app.get("/api/admin/subscriptions")
def admin_subscriptions(admin: User = Depends(require_admin)):
    with get_session() as s:
        ents = s.exec(select(Entitlement).where(Entitlement.plan_code != "free")
                      .order_by(Entitlement.updated_at.desc())).all()
        users = {u.id: u.username for u in s.exec(select(User)).all()}
        plans = {p.code: p.name for p in s.exec(select(Plan)).all()}
        rows = [{"user_id": e.user_id, "username": users.get(e.user_id, ""),
                 "tool": e.tool, "plan_code": e.plan_code,
                 "plan_name": plans.get(e.plan_code, e.plan_code), "period": e.period,
                 "used": e.used, "status": e.status,
                 "expire_at": str(e.expire_at) if e.expire_at else None,
                 "updated_at": str(e.updated_at)} for e in ents]
    return {"rows": rows}


# ---------- 管理员：会员开通记录（流水，含每笔起止时间） ----------
@app.get("/api/admin/membership-records")
def admin_membership_records(admin: User = Depends(require_admin),
                             tool: str = "", limit: int = 200):
    with get_session() as s:
        q = select(MembershipRecord).order_by(MembershipRecord.id.desc())
        if tool:
            q = q.where(MembershipRecord.tool == tool)
        rows = s.exec(q.limit(min(max(limit, 1), 500))).all()
        return {"rows": [{
            "id": r.id, "user_id": r.user_id, "username": r.username,
            "tool": r.tool, "plan_code": r.plan_code, "plan_name": r.plan_name,
            "period": r.period, "action": r.action, "source": r.source,
            "amount": r.amount, "order_no": r.order_no,
            "start_at": str(r.start_at) if r.start_at else None,
            "expire_at": str(r.expire_at) if r.expire_at else None,
            "created_at": str(r.created_at),
        } for r in rows]}


# ---------- 管理员：开发工具（按需生成数据库脚本等，不直接改库） ----------
@app.get("/api/admin/devtools")
def admin_devtools(admin: User = Depends(require_admin)):
    return {"tools": translate_metadata(devtools_mod.DEVTOOLS)}


@app.post("/api/admin/devtools/{key}")
def admin_devtools_run(key: str, admin: User = Depends(require_admin)):
    if key not in {t["key"] for t in devtools_mod.DEVTOOLS}:
        raise HTTPException(404, "未知开发工具")
    try:
        return {"key": key, "result": translate_metadata(devtools_mod.run(key))}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"生成失败：{e}")


# ---------- 管理员：采集任务总览 ----------
@app.get("/api/admin/tasks")
def admin_tasks(admin: User = Depends(require_admin), limit: int = 100):
    with get_session() as s:
        rows = s.exec(select(CollectTask).order_by(CollectTask.id.desc())
                      .limit(min(limit, 500))).all()
        users = {u.id: u.username for u in s.exec(select(User)).all()}
        return {"rows": [{**_task_view(t), "username": users.get(t.user_id, "")} for t in rows]}


# ---------- 管理员：运营报表 ----------
@app.get("/api/admin/stats/revenue")
def stats_revenue(days: int = 30, admin: User = Depends(require_admin)):
    from datetime import date, timedelta
    days = max(1, min(days, 180))
    start = (date.today() - timedelta(days=days - 1)).isoformat()
    with get_session() as s:
        # 总收入（含充值 + 订阅；测试开通记 0）
        total_income = s.exec(select(func.coalesce(func.sum(RechargeRecord.amount), 0.0))).one()
        # 已支付订阅收入（线上）
        sub_income = s.exec(select(func.coalesce(func.sum(PayOrder.amount), 0.0))
                            .where(PayOrder.kind == "subscription", PayOrder.status == "paid",
                                   PayOrder.method != "balance")).one()
        # 各工具使用量（成功）
        by_tool = s.exec(select(UsageRecord.tool, func.count(UsageRecord.id))
                         .where(UsageRecord.status == "success")
                         .group_by(UsageRecord.tool)).all()
        # 计费类型分布
        by_billing = s.exec(select(UsageRecord.billing, func.count(UsageRecord.id))
                            .where(UsageRecord.status == "success")
                            .group_by(UsageRecord.billing)).all()
        # 在订套餐分布（非 free、active）
        by_plan = s.exec(select(Entitlement.plan_code, func.count(Entitlement.id))
                         .where(Entitlement.plan_code != "free", Entitlement.status == "active")
                         .group_by(Entitlement.plan_code)).all()
        active_subs = s.exec(select(func.count(Entitlement.id))
                             .where(Entitlement.plan_code != "free",
                                    Entitlement.status == "active")).one()
        # 按日：收入 / 订阅订单数 / 使用量
        inc = _by_day(s.exec(select(func.date(RechargeRecord.created_at), func.sum(RechargeRecord.amount))
                             .where(func.date(RechargeRecord.created_at) >= start)
                             .group_by(func.date(RechargeRecord.created_at))).all())
        subc = _by_day(s.exec(select(func.date(PayOrder.created_at), func.count(PayOrder.id))
                              .where(PayOrder.kind == "subscription", PayOrder.status == "paid",
                                     func.date(PayOrder.created_at) >= start)
                              .group_by(func.date(PayOrder.created_at))).all())
        usg = _by_day(s.exec(select(func.date(UsageRecord.created_at), func.count(UsageRecord.id))
                             .where(UsageRecord.status == "success",
                                    func.date(UsageRecord.created_at) >= start)
                             .group_by(func.date(UsageRecord.created_at))).all())
    daily = []
    for i in range(days):
        d = (date.today() - timedelta(days=days - 1 - i)).isoformat()
        daily.append({"date": d, "income": round(float(inc.get(d, 0) or 0), 2),
                      "new_subs": int(subc.get(d, 0) or 0), "uses": int(usg.get(d, 0) or 0)})
    return {
        "total_income": round(float(total_income), 2),
        "subscription_income": round(float(sub_income), 2),
        "balance_income": round(float(total_income) - float(sub_income), 2),
        "active_subscriptions": int(active_subs),
        "by_tool": [{"tool": t, "count": int(c)} for t, c in by_tool],
        "by_billing": [{"billing": b, "count": int(c)} for b, c in by_billing],
        "by_plan": [{"plan_code": p, "count": int(c)} for p, c in by_plan],
        "daily": daily,
    }


# ---------- 前端（Vue 构建产物）----------
# 生产：托管 web/dist；SPA history 路由回退到 index.html。
# 开发：前端跑在 Vite(:5173)，此处 dist 不存在时给出提示。
if (DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(DIST_DIR / "assets")), name="assets")


@app.get("/{full_path:path}")
def spa(full_path: str):
    # 已移除或未知的接口不能回退成 HTTP 200 的网页壳。
    if full_path.startswith(("api/", "internal/")):
        raise HTTPException(404, "接口不存在")
    # 旧版公开截图包含受限平台入口；即使构建目录里残留文件也不能继续公开。
    if full_path in {"help/img/desktop-home.png", "help/img/web-console.png"}:
        return PlainTextResponse("该历史截图已下线。", status_code=410)
    if not full_path and (DIST_DIR / "index.html").is_file():
        return FileResponse(DIST_DIR / "index.html")
    # 优先返回 dist 根目录下真实存在的静态文件（robots.txt / sitemap.xml / llms.txt /
    # favicon.svg / og-image.svg 等 SEO/GEO 资源）；命中不到再回退到 SPA 的 index.html。
    if full_path:
        try:
            candidate = (DIST_DIR / full_path).resolve()
            candidate.relative_to(DIST_DIR.resolve())  # 防目录穿越
            if candidate.is_file():
                return FileResponse(candidate)
            # 目录（如 /help/ 帮助中心）→ 回退到该目录下的 index.html（静态子站的目录首页），
            # 否则「带斜杠的目录 URL」会误落到 SPA index.html、被前端路由 redirect 走。
            if candidate.is_dir() and (candidate / "index.html").is_file():
                return FileResponse(candidate / "index.html")
        except (ValueError, OSError):
            pass
    # Public pages are prerendered; private/unknown SPA routes need the clean app shell.
    index = DIST_DIR / "app-shell.html"
    if not index.exists():
        index = DIST_DIR / "index.html"
    if index.exists():
        return FileResponse(index)
    return PlainTextResponse(
        "前端尚未构建。开发请运行 Vite（npm run dev），生产请先 `npm run build` 生成 web/dist。",
        status_code=200)
