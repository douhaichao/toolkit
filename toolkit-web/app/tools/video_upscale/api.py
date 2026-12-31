"""视频超清（720P→1440P 超分）接口（/api/video-upscale/*）。

流程（服务器编排，desktop 只做 UI）：
  1) POST /upload            desktop 传本机 720P 视频 → 校验/落临时盘 → 建任务（pending）
  2) POST /jobs/{id}/start   desktop 选模式启动（CYOK 带用户 AK/SK）→ 计费校验 → 后台异步：
       平台 OSS 上传源 → SuperResolveVideo（CYOK 用用户 AK/SK、代理用平台 AK/SK 签名）→ 转存成片 → 扣费
  3) GET  /jobs/{id}         轮询状态/进度/成片直链
  4) GET  /jobs             历史列表
  5) GET  /quota            附件存储额度/已用/剩余/单价/余额

计费分两笔（各算各的）：
  · 附件 OSS 上传费：两模式统一——每日免费 N 次 + 超额 ¥/次（见 oss_billing）。OSS 桶始终平台上海桶。
  · 超分算力费：SuperResolveVideo 需 AK/SK 签名——CYOK 用用户自己的 AK/SK（费用走用户账户、平台不收）、
    代理用平台 AK/SK 按视频时长收（pricing.estimate_upscale）。用户 AK/SK 仅随 /start 临时用、不入库。
"""
from __future__ import annotations

import asyncio
import secrets
from datetime import datetime
from functools import partial
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import select

from app.core import oss_billing, settings_store as store
from app.core import wallet
from app.core.auth import get_current_user
from app.core.billing import BillingError
from app.core.config import settings
from app.core.i18n import translate
from app.core.db import UpscaleJob, UsageRecord, User, WalletTransaction, get_session
from app.core.sk_usage import is_banned
from app.tools.ai_proxy import pricing
from app.tools.video_rewrite import storage as rw_storage
from app.tools.video_upscale import billing, oss_sh, viapi

router = APIRouter(prefix="/api/video-upscale", tags=["video-upscale"])

# 接口支持的视频格式（对齐落地方案文档 §3.1：MP4/AVI/MKV/MOV/FLV/TS/MPG/MXF + 常见 web 容器）
ALLOWED_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".flv", ".ts", ".mpg", ".mpeg", ".mxf", ".webm"}
# 源视频临时落盘目录（超分提交后即删；不做长期存储）
TMP_DIR = settings.media_dir / "upscale"


def _job_view(j: UpscaleJob) -> dict:
    return {"id": j.id, "filename": j.filename, "size": j.size, "duration": j.duration,
            "status": j.status, "stage": j.stage, "video_url": j.video_url,
            "billing": j.billing, "cost": j.cost, "error": translate(j.error),
            "created_at": str(j.created_at), "updated_at": str(j.updated_at)}


def _job_set(job_id: int, **fields) -> None:
    fields.setdefault("updated_at", datetime.utcnow())
    with get_session() as s:
        j = s.get(UpscaleJob, job_id)
        if not j:
            return
        for k, v in fields.items():
            setattr(j, k, v)
        s.add(j); s.commit()


@router.get("/quota")
def get_quota(user: User = Depends(get_current_user)):
    ok, reason = viapi.available()
    with get_session() as s:
        view = billing.quota_view(s, user.id)
        u = s.get(User, user.id)
        bal = wallet.total_balance(u)
        view["oss"] = oss_billing.quota_view(s, user.id)   # 附件存储额度（两模式统一）
    view["enabled"] = ok
    view["reason"] = reason
    view["max_mb"] = settings.video_upscale_max_mb
    view["max_seconds"] = settings.video_upscale_max_seconds
    # 代理模式计费信息：按秒单价 + 当前余额 + 开关（CYOK 只收存储费、不收模型计算费）
    view["proxy_enabled"] = store.feature_enabled("proxy_enabled")
    view["proxy_price_per_sec"] = pricing.price_table()["video-upscale"]["price"]
    view["balance"] = bal
    return view


@router.get("/jobs")
def list_jobs(limit: int = 10, offset: int = 0, user: User = Depends(get_current_user)):
    """分页历史：limit(1-50)/offset，返回 rows + total 供前端分页。"""
    limit = min(max(int(limit), 1), 50)
    offset = max(int(offset), 0)
    with get_session() as s:
        total = len(s.exec(select(UpscaleJob.id).where(UpscaleJob.user_id == user.id)).all())
        rows = s.exec(select(UpscaleJob).where(UpscaleJob.user_id == user.id)
                      .order_by(UpscaleJob.id.desc()).offset(offset).limit(limit)).all()
        return {"rows": [_job_view(j) for j in rows], "total": total,
                "limit": limit, "offset": offset}


@router.get("/jobs/{job_id}")
def get_job(job_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        j = s.get(UpscaleJob, job_id)
        if not j or j.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        return _job_view(j)


@router.post("/upload")
async def upload_video(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    """上传本机 720P 视频：校验类型/大小/时长，流式落临时盘，建一条 pending 任务。"""
    ok, reason = viapi.available()
    if not ok:
        raise HTTPException(503, reason)
    if not oss_sh.is_configured():
        raise HTTPException(501, "服务器未配置上海超分中转 OSS（configured storage），暂无法使用视频超清")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(422, f"不支持的文件类型：{ext or '未知'}（支持 "
                                 f"{'/'.join(sorted(ALLOWED_EXT))}）")
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    stored = f"{secrets.token_hex(16)}{ext}"
    dest = TMP_DIR / stored
    max_bytes = settings.video_upscale_max_mb * 1024 * 1024
    size = 0
    try:
        with dest.open("wb") as f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    rw_storage._unlink_quietly(dest)
                    raise HTTPException(413, f"文件超过大小上限（{settings.video_upscale_max_mb}MB，接口限 ≤1GB）")
                f.write(chunk)
    except HTTPException:
        raise
    except OSError as e:
        rw_storage._unlink_quietly(dest)
        raise HTTPException(500, f"保存失败：{e}")
    finally:
        await file.close()
    if size == 0:
        rw_storage._unlink_quietly(dest)
        raise HTTPException(422, "空文件")

    duration = rw_storage.probe_duration(dest)
    if settings.video_upscale_max_seconds and duration and duration > settings.video_upscale_max_seconds:
        rw_storage._unlink_quietly(dest)
        raise HTTPException(413, f"视频时长 {int(duration)}s 超过上限（{settings.video_upscale_max_seconds}s）")

    with get_session() as s:
        j = UpscaleJob(user_id=user.id, filename=(file.filename or stored)[:255],
                       stored_name=stored, size=size, duration=duration,
                       status="pending", stage="uploaded")
        s.add(j); s.commit(); s.refresh(j)
        return _job_view(j)


class PresignIn(BaseModel):
    filename: str = ""
    size: int = 0


@router.post("/presign")
def presign_source(body: PresignIn, user: User = Depends(get_current_user)):
    """源视频直传：签发上海 OSS 的临时 PUT 直链，desktop 直接把 720P 视频传到桶（不经服务器中转）。

    返回 {id, put_url, source_key}：desktop 用 put_url 直传后，再调 /jobs/{id}/start 启动超分。
    大小以直传后服务端 HEAD 为准（防伪造），这里 size 仅作早期提示。
    """
    ok, reason = viapi.available()
    if not ok:
        raise HTTPException(503, reason)
    if not oss_sh.is_configured():
        raise HTTPException(501, "服务器未配置上海超分中转 OSS（configured storage），暂无法使用视频超清")
    ext = Path(body.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(422, f"不支持的文件类型：{ext or '未知'}（支持 "
                                 f"{'/'.join(sorted(ALLOWED_EXT))}）")
    max_bytes = settings.video_upscale_max_mb * 1024 * 1024
    if body.size and body.size > max_bytes:
        raise HTTPException(413, f"文件超过大小上限（{settings.video_upscale_max_mb}MB，接口限 ≤1GB）")

    tag = secrets.token_hex(12)
    source_key = f"{oss_sh.SOURCE_PREFIX}{tag}{ext}"
    try:
        put_url = oss_sh.presign_put(source_key, expires=1800)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"签发直传链接失败：{str(e)[:200]}")
    with get_session() as s:
        j = UpscaleJob(user_id=user.id, filename=(body.filename or f"{tag}{ext}")[:255],
                       stored_name="", size=int(body.size or 0), duration=0.0,
                       status="pending", stage="uploaded", source_key=source_key)
        s.add(j); s.commit(); s.refresh(j)
        return {"id": j.id, "put_url": put_url, "source_key": source_key}


def _platform_akey() -> tuple[str, str]:
    """代理模式用平台 AK/SK（与超分中转桶 configured storage 同一主账号；复用 oss_access_key_*）。"""
    return (store.get_str("oss_access_key_id", "").strip(),
            store.get_str("oss_access_key_secret", "").strip())


def _probe_signed_seconds(source_key: str) -> float:
    """ffprobe 探测 OSS 源视频时长（秒）：签发签名直链后直接探测；失败返回 0。"""
    import subprocess
    try:
        url = oss_sh.signed_get_url(source_key, expires=1800)
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", url],
            capture_output=True, text=True, timeout=60)
        return float((out.stdout or "0").strip() or 0)
    except Exception:  # noqa: BLE001
        return 0.0


class StartIn(BaseModel):
    mode: str = "cyok"                 # cyok=用户自己的 AK/SK 跑超分(平台不收算力费)；official=平台 AK/SK 按秒收算力费
    access_key_id: str = ""            # 仅 cyok 需要（用户阿里云 AK/SK，仅临时用、不入库）
    access_key_secret: str = ""
    bit_rate: int | None = None


@router.post("/jobs/{job_id}/start")
async def start_job(job_id: int, body: StartIn, user: User = Depends(get_current_user)):
    """启动超分：上传源一律用平台 OSS；超分计算 CYOK 用用户自己的 AK/SK 签名、代理用平台 AK/SK。

    SuperResolveVideo 接口需 AK/SK 签名（不只是 OSS 上传），故 CYOK 必须带用户 AK/SK；仅临时用、不入库。
    附件 OSS 上传费两模式统一（每日免费 N 次 + 超额 ¥/次）；代理另按视频时长收算力费，CYOK 不收算力费。
    """
    ready, reason = viapi.available()
    if not ready:
        raise HTTPException(503, reason)
    if not oss_sh.is_configured():
        raise HTTPException(503, "未配置视频存储")
    official = (body.mode == "official")
    if official:
        if not store.feature_enabled("proxy_enabled"):
            raise HTTPException(503, "代理模式暂未开放，请切换为自己的 Key（CYOK）")
        ak, sk = _platform_akey()
        if not ak or not sk:
            raise HTTPException(503, "服务器未配置平台阿里云 AK/SK，暂无法使用代理模式超清")
    else:
        ak = (body.access_key_id or "").strip()
        sk = (body.access_key_secret or "").strip()
        if not ak or not sk:
            raise HTTPException(400, "CYOK 模式请提供你的阿里云 AccessKeyId / AccessKeySecret，或切换为代理模式")

    txn_id = None
    oss_ticket_id = None
    with get_session() as s:
        j = s.get(UpscaleJob, job_id)
        if not j or j.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        if j.status in ("running", "success"):
            raise HTTPException(409, "任务已在处理或已完成")
        u = s.get(User, user.id)
        # 代理模式前置校验（风控 + 时长）——放在存储扣费前，避免拒绝时的扣费/退费空转
        dur = 0.0
        if official:
            if not user.is_admin and is_banned(s, user.id):
                raise HTTPException(403, "该账号已被限制使用平台 AI 能力，请联系客服")
            # 按视频时长计价：优先用上传时探测的 duration，否则 ffprobe 源直链
            dur = j.duration or _probe_signed_seconds(j.source_key)
            if dur <= 0:
                raise HTTPException(422, "无法确定视频时长（源探测失败），请重试")
        # 存储费（两模式统一）：占一次附件额度，超免费额度则从余额预扣，余额不足在此 402
        try:
            ticket = oss_billing.charge_attachment(
                s, u, kind="upscale", title=(j.filename or "视频超清"))
        except BillingError as e:
            raise HTTPException(e.code, e.message)
        oss_ticket_id = ticket.id
        if official:
            cost, _ = pricing.estimate_upscale(dur)
            try:
                txn = wallet.pre_consume(s, user.id, biz="upscale", model="SuperResolveVideo",
                                         title=f"视频超清 · {int(round(dur))}秒", amount=cost)
            except BillingError as e:
                oss_billing.void(s, ticket)   # 计算费不足：退回刚扣的存储费
                raise HTTPException(e.code, e.message)
            txn_id = txn.id
            j.billing = "per_use"; j.cost = cost; j.duration = j.duration or dur
        else:
            j.billing = "free"; j.cost = 0.0
        j.status = "running"; j.stage = "uploading_oss"; j.error = ""
        j.updated_at = datetime.utcnow()
        s.add(j); s.commit()

    asyncio.create_task(_run_upscale(job_id, user.id, ak, sk, body.bit_rate,
                                     official, txn_id, oss_ticket_id))
    return {"id": job_id, "status": "running", "stage": "uploading_oss"}


async def _run_upscale(job_id: int, user_id: int, ak: str, sk: str,
                       bit_rate: int | None, official: bool, txn_id: int | None,
                       oss_ticket_id: int | None = None) -> None:
    """后台执行：上传源→超分→转存成片→（代理模式）结算/退款。阻塞步骤丢线程池，事件循环不被卡。"""
    loop = asyncio.get_running_loop()
    with get_session() as s:
        j = s.get(UpscaleJob, job_id)
        stored_name, filename, source_key = (j.stored_name, j.filename, j.source_key) if j else ("", "", "")
    local = (TMP_DIR / stored_name) if stored_name else None
    tag = secrets.token_hex(12)
    if not source_key:   # 多部分上传路径：源在本机临时盘，需先传 OSS
        ext = Path(filename).suffix.lower() or ".mp4"
        source_key = f"{oss_sh.SOURCE_PREFIX}{tag}{ext}"
    final_key = f"{oss_sh.FINAL_PREFIX}{tag}.mp4"

    def _stage(stage: str) -> None:
        _job_set(job_id, stage=stage)

    def _cleanup_local() -> None:
        if local:
            rw_storage._unlink_quietly(local)

    try:
        # 1) 备好上海 OSS 源直链供阿里云拉取
        if stored_name:
            # 多部分上传：本机临时文件传 OSS（平台 AK/SK）
            await loop.run_in_executor(viapi.EXECUTOR, oss_sh.upload_file, str(local), source_key)
            _job_set(job_id, source_key=source_key)
        else:
            # 预签名直传：源已在 OSS，HEAD 校验直传成功 + 大小合规
            size = await loop.run_in_executor(viapi.EXECUTOR, oss_sh.head_size, source_key)
            max_bytes = settings.video_upscale_max_mb * 1024 * 1024
            if size <= 0:
                raise RuntimeError("源视频直传失败或为空，请重试")
            if size > max_bytes:
                raise RuntimeError(f"源视频超过大小上限（{settings.video_upscale_max_mb}MB）")
            _job_set(job_id, size=size)
        src_url = await loop.run_in_executor(viapi.EXECUTOR, oss_sh.signed_get_url, source_key,
                                             max(3600, settings.video_upscale_poll_timeout + 600))
        # 2) SuperResolveVideo（用户 AK/SK 代签）→ 超分成片临时直链（30min）
        #    bit_rate/on_stage 是关键字专用参数，run_in_executor 只接收位置参数，故用 partial 绑定
        temp_url = await loop.run_in_executor(
            viapi.EXECUTOR,
            partial(viapi.super_resolve, src_url, ak, sk, bit_rate=bit_rate, on_stage=_stage))
        # 3) 30 分钟内转存成片到平台 OSS（自有空间），返回可下载签名直链
        _stage("transferring")
        final_url = await loop.run_in_executor(
            viapi.EXECUTOR, oss_sh.transfer_url_to_oss, temp_url, final_key, TMP_DIR)
    except Exception as e:  # noqa: BLE001
        _cleanup_local()
        if official and txn_id:      # 代理模式失败：预扣的计算费原路退回
            with get_session() as s:
                wallet.refund(s, txn_id, reason=str(e)[:200])
        if oss_ticket_id:            # 失败：退回存储费 + 不占当日免费额度
            with get_session() as s:
                oss_billing.void(s, oss_ticket_id)
        _job_set(job_id, status="failed", stage="done", error=str(e)[:250])
        with get_session() as s:
            s.add(UsageRecord(user_id=user_id, tool=billing.TOOL_ID, title=filename,
                              status="failed", detail=str(e)[:300],
                              billing=("per_use" if official else "free"), channel="desktop"))
            s.commit()
        return

    # 4) 成功：结算存储费 + 代理模式结算计算费预扣（金额已定，无差额）+ 记录 + 清理本机临时源
    _cleanup_local()
    if oss_ticket_id:
        with get_session() as s:
            oss_billing.settle(s, oss_ticket_id)
    final_cost = 0.0
    if official and txn_id:
        with get_session() as s:
            wallet.settle(s, txn_id)
            t = s.get(WalletTransaction, txn_id)
            final_cost = t.final_cost if t else 0.0
    with get_session() as s:
        s.add(UsageRecord(user_id=user_id, tool=billing.TOOL_ID, title=filename,
                          size=0, cost=final_cost, status="success",
                          billing=("per_use" if official else "free"), channel="desktop"))
        s.commit()
    _job_set(job_id, status="success", stage="done", video_url=final_url,
             billing=("per_use" if official else "free"), cost=final_cost)


@router.delete("/jobs/{job_id}")
def delete_job(job_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        j = s.get(UpscaleJob, job_id)
        if not j or j.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        if j.stored_name:
            rw_storage._unlink_quietly(TMP_DIR / j.stored_name)
        s.delete(j); s.commit()
    return {"ok": True}
