"""视频文案二创：素材来源与管理接口（/api/video-rewrite/*）。

二创的「文字解析 / AI 文案优化 / 对口型合成」全部在桌面端本地完成（自带 Key、桌面直连云、
服务器不碰任何用户 Key）。后端只保留「素材/文件」相关接口：上传、导入、预览、公网直链、
合成输入中转上传，以及本机 ASR 产物落库。原先的服务器侧 BYOK（LLM 改写 / 线上语音识别 /
数字人合成凭证与编排）已随 rewrite.py / asr_cloud.py / synth.py 一并下线。

鉴权：常规 XHR 接口走 header token（get_current_user）；预览走 query token（浏览器 <video> 直取），
与 /download 一致。素材严格按 user 隔离。
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import mimetypes
import secrets
import shutil
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import select

from app.core.auth import get_current_user
from app.core.billing import BillingError
from app.core.config import settings
from app.core.db import MediaAsset, RewriteJob, User, get_session
from app.core import oss, oss_billing, session_store, settings_store as store
from app.tools.video_rewrite import asr, bailian_video, storage


# ---------- 附件存储计费（统一：每日免费 N 次 + 超额 ¥/次，见 app/core/oss_billing.py） ----------
# 走平台 OSS 临时区的 ephemeral 直链（合成输入 / 链接直提）都占一次附件额度：
#   ticket_id = _charge_attachment(user, kind=..., title=...)   # 余额不足 → 402
#   try: ...OSS 直传... ; _settle_attachment(ticket_id)          # 成功：结算存储费
#   except: _void_attachment(ticket_id); raise                   # 失败：退款并不占额度
def _charge_attachment(user: User, *, kind: str, title: str = "") -> int:
    with get_session() as s:
        u = s.get(User, user.id)
        try:
            t = oss_billing.charge_attachment(s, u, kind=kind, title=title)
        except BillingError as e:
            raise HTTPException(e.code, e.message)
        return t.id


def _settle_attachment(ticket_id: int | None) -> None:
    if ticket_id:
        with get_session() as s:
            oss_billing.settle(s, ticket_id)


def _void_attachment(ticket_id: int | None) -> None:
    if ticket_id:
        with get_session() as s:
            oss_billing.void(s, ticket_id)

router = APIRouter(prefix="/api/video-rewrite", tags=["video-rewrite"])


class ImportIn(BaseModel):
    task_id: int


def _asset_view(a: MediaAsset) -> dict:
    return {"id": a.id, "source": a.source, "origin_task_id": a.origin_task_id,
            "filename": a.filename, "size": a.size, "duration": a.duration,
            "status": a.status, "created_at": str(a.created_at)}


def _job_brief(j: RewriteJob) -> dict:
    return {"job_id": j.id, "status": j.status, "transcript": j.transcript,
            "rewritten": j.rewritten, "error": j.error}


def _job_view(j: RewriteJob) -> dict:
    return {"id": j.id, "asset_id": j.asset_id, "status": j.status,
            "transcript": j.transcript, "rewritten": j.rewritten,
            "synth_status": j.synth_status, "error": j.error,
            "updated_at": str(j.updated_at)}


def _job_set(job_id: int, **fields) -> None:
    with get_session() as s:
        j = s.get(RewriteJob, job_id)
        if not j:
            return
        for k, v in fields.items():
            setattr(j, k, v)
        s.add(j); s.commit()


@router.get("/assets")
def list_assets(user: User = Depends(get_current_user)):
    rows = storage.list_assets(user.id)
    # 每条素材附最近一次任务（含转写/改写产物），便于刷新后恢复展示（一次查询，避免 N+1）
    with get_session() as s:
        jobs = s.exec(select(RewriteJob).where(RewriteJob.user_id == user.id)
                      .order_by(RewriteJob.id.desc())).all()
    latest: dict[int, RewriteJob] = {}
    for j in jobs:
        latest.setdefault(j.asset_id, j)
    out = []
    for a in rows:
        v = _asset_view(a)
        j = latest.get(a.id)
        v["job"] = _job_brief(j) if j else None
        out.append(v)
    return {"rows": out, "limit": settings.media_max_per_user, "used": len(rows),
            "asr_enabled": asr.available()[0]}


@router.get("/importable")
def importable(user: User = Depends(get_current_user)):
    """可从下载中心/历史导入为素材的成功采集任务（本人、成品文件仍在）。"""
    rows = storage.importable_tasks(user.id)
    return {"rows": [{"task_id": t.id, "tool": t.tool, "title": t.title,
                      "nickname": t.nickname, "size": t.size,
                      "filename": t.filename, "created_at": str(t.created_at)}
                     for t in rows]}


@router.post("/assets/upload")
async def upload_asset(file: UploadFile = File(...),
                       user: User = Depends(get_current_user)):
    """上传本地视频为素材：校验类型/大小/时长/数量上限，流式落盘（防大文件占内存）。"""
    ext = Path(file.filename or "").suffix.lower()
    if ext not in storage.ALLOWED_EXT:
        raise HTTPException(422, f"不支持的文件类型：{ext or '未知'}（支持 "
                                 f"{'/'.join(sorted(storage.ALLOWED_EXT))}）")
    if storage.user_asset_count(user.id) >= settings.media_max_per_user:
        raise HTTPException(409, f"素材数量已达上限（{settings.media_max_per_user}），请先删除部分素材")

    stored = storage.new_stored_name(ext)
    dest = storage.target_path(stored)
    max_bytes = settings.media_max_mb * 1024 * 1024
    size = 0
    try:
        with dest.open("wb") as f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    storage._unlink_quietly(dest)
                    raise HTTPException(413, f"文件超过大小上限（{settings.media_max_mb}MB）")
                f.write(chunk)
    except HTTPException:
        raise
    except OSError as e:
        storage._unlink_quietly(dest)
        raise HTTPException(500, f"保存失败：{e}")
    finally:
        await file.close()

    if size == 0:
        storage._unlink_quietly(dest)
        raise HTTPException(422, "空文件")

    duration = storage.probe_duration(dest)
    if settings.media_max_seconds and duration and duration > settings.media_max_seconds:
        storage._unlink_quietly(dest)
        raise HTTPException(413, f"视频时长 {int(duration)}s 超过上限（{settings.media_max_seconds}s）")

    asset = storage.register_upload(user.id, file.filename or stored, stored, size, duration)
    return _asset_view(asset)


# ---------- 合成输入临时上传（→ OSS 挂载目录，公网直链，24h 有效） ----------
# 火山方舟等云端合成需公网可拉取的直链；把「录音 / 出镜视频」上传到 download_dir
# （prod 指向 OSS 挂载点 /mnt/oss/file），经 download_domain 暴露为直链。
# 文件仅临时存放，由 ops._cleanup_exports 按 result_ttl_hours(=24h) 递归清理，无需另建清理。
EPHEMERAL_SUBDIR = "ephemeral"
# 允许视频（同素材）+ 常见音频（录音）+ 图片（图生视频/对口型首帧等生成类输入）扩展名
EPHEMERAL_EXT = storage.ALLOWED_EXT | {".mp3", ".wav", ".m4a", ".aac", ".ogg"} \
    | {".jpg", ".jpeg", ".png", ".webp"}


def _ephemeral_public_url(name: str) -> str | None:
    """把临时文件名拼成公网直链；未配 download_domain 时返回 None（云端拉不到）。"""
    base = (settings.download_domain or store.get_str("download_domain", "")).rstrip("/")
    if not base:
        return None
    return f"{base}/{EPHEMERAL_SUBDIR}/{name}"


def _ephemeral_use_mount() -> bool:
    """是否走「复制进 download_dir 挂载区」拿直链的路径。

    仅 prod 成立：那里 download_dir 才是真实 OSS 挂载，写进去即公网可读。
    dev 的 download_dir 是本地磁盘，即便 .env.dev 配了 download_domain（指向 prod OSS 域名），
    文件也只落在本机、云端拉不到——必须改走 OSS SDK 直传。否则返回的直链指向 OSS 但对象不存在，
    第三方云 GET 时 404（表现为声音复刻 415 download audio failed:404、图生视频拉不到素材等）。
    """
    return settings.is_prod and _ephemeral_public_url("_probe") is not None


def _put_ephemeral(src: Path, ext: str | None = None) -> dict:
    """把本机文件放进 OSS 临时区（configured storage 桶 / ephemeral 目录），返回 {url, name, expires_hours}。

    两条上传路径同一桶同一前缀、共用 24h 清理策略：
      1) prod：download_dir 即 OSS 挂载区，复制进去即上传（走 _ephemeral_public_url 直链）；
      2) 本地开发（无挂载）：OSS SDK 直传（配置见 系统设置→应用分发）。
    两者都没有则抛 501。供「素材直链」与「链接直提直链」共用，行为/限制完全一致。
    """
    suffix = (ext or src.suffix or ".mp4").lower()
    name = f"{secrets.token_hex(16)}{suffix}"
    ttl = int(getattr(settings, "result_ttl_hours", 24) or 24)
    if _ephemeral_use_mount():
        ep_dir = settings.download_dir / EPHEMERAL_SUBDIR
        ep_dir.mkdir(parents=True, exist_ok=True)
        dest = ep_dir / name
        try:
            shutil.copyfile(src, dest)   # 复制进 OSS 挂载区（= 上传到 configured storage 桶）
        except OSError as e:
            storage._unlink_quietly(dest)
            raise HTTPException(500, f"复制素材到 OSS 临时区失败：{e}")
        return {"url": _ephemeral_public_url(name), "name": name, "expires_hours": ttl}
    if oss.is_configured():
        try:
            url = oss.upload_file(src, f"{EPHEMERAL_SUBDIR}/{name}")
        except Exception as e:  # noqa: BLE001
            raise HTTPException(500, f"素材直传 OSS 失败：{e}")
        return {"url": url, "name": name, "expires_hours": ttl}
    raise HTTPException(501, "未配置公网下载域名（download_domain）或 OSS 直传（系统设置→应用分发），"
                             "无法为素材提供公网直链")


@router.post("/ephemeral-upload")
async def ephemeral_upload(file: UploadFile = File(...),
                           user: User = Depends(get_current_user)):
    """把合成输入（录音 / 出镜视频）上传到 OSS 临时区，返回 24h 有效的公网直链。

    仅供第三方云（火山方舟）临时拉取，非长期存储；到期由 cleanup_exports 清理。
    prod 走 download_dir OSS 挂载区 + download_domain 直链；本地开发（无挂载）回退 OSS SDK
    直传（配置见 系统设置→应用分发），两者都没有才报错。
    """
    ext = Path(file.filename or "").suffix.lower()
    if ext not in EPHEMERAL_EXT:
        raise HTTPException(422, f"不支持的文件类型：{ext or '未知'}（支持 "
                                 f"{'/'.join(sorted(EPHEMERAL_EXT))}）")
    if not _ephemeral_use_mount() and not oss.is_configured():
        raise HTTPException(501, "当前服务器暂不支持把素材提供给云端处理（管理员需配置公网下载域名 "
                                 "download_domain 或 OSS 直传，见 系统设置→应用分发）")

    # 附件存储计费：占一次附件额度（超免费额度即从余额预扣，余额不足在此 402）；失败退回。
    ticket_id = _charge_attachment(user, kind="ephemeral", title=(file.filename or ""))
    try:
        ep_dir = settings.download_dir / EPHEMERAL_SUBDIR
        ep_dir.mkdir(parents=True, exist_ok=True)
        name = f"{secrets.token_hex(16)}{ext}"
        dest = ep_dir / name
        max_bytes = settings.media_max_mb * 1024 * 1024
        size = 0
        try:
            with dest.open("wb") as f:
                while True:
                    chunk = await file.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        storage._unlink_quietly(dest)
                        raise HTTPException(413, f"文件超过大小上限（{settings.media_max_mb}MB）")
                    f.write(chunk)
        except HTTPException:
            raise
        except OSError as e:
            storage._unlink_quietly(dest)
            raise HTTPException(500, f"保存失败：{e}")
        finally:
            await file.close()
        if size == 0:
            storage._unlink_quietly(dest)
            raise HTTPException(422, "空文件")

        url = _ephemeral_public_url(name) if _ephemeral_use_mount() else None
        if url is None:   # dev（或未挂载）：OSS SDK 直传同桶同前缀，返回云端可拉取的公网直链
            try:
                url = oss.upload_file(dest, f"{EPHEMERAL_SUBDIR}/{name}")
            except Exception as e:
                storage._unlink_quietly(dest)
                raise HTTPException(500, f"合成输入直传 OSS 失败：{e}")
    except Exception:
        _void_attachment(ticket_id)
        raise
    _settle_attachment(ticket_id)

    ttl = int(getattr(settings, "result_ttl_hours", 24) or 24)
    from app.tools.video_insight.media import register_upload
    reference = register_upload(user.id, name=name, url=url, size=size,
                                storage_kind="mount" if _ephemeral_use_mount() else "oss")
    return {"url": url, "name": name, "size": size,
            "expires_hours": ttl, **reference}


@router.post("/assets/{asset_id}/ephemeral-url")
def asset_ephemeral_url(asset_id: int, user: User = Depends(get_current_user)):
    """把「素材视频」放进 OSS 临时区（configured storage 桶 / ephemeral 目录），返回 24h 公网直链。

    供桌面端把出镜视频交给第三方云（阿里云百炼合成 / 视频转文本）公网拉取——走 download_domain
    的 CDN 直链（site.example.invalid），而非 site_domain 应用域名，更稳、可被云端白名单拉取。
    两条上传路径，产物同一桶同一前缀、共用 24h 清理策略：
      1) prod：download_dir 即 OSS 挂载区，文件复制进去即上传（走 _ephemeral_public_url 直链）；
      2) 本地开发（无挂载/未配 download_domain）：用 OSS SDK 直传（配置见 系统设置→应用分发），
         这样 dev 后端（localhost）也能给云端可拉取的公网直链，无需切环境。
    """
    a = storage.get_asset(user.id, asset_id)
    if not a:
        raise HTTPException(404, "素材不存在")
    src = storage.target_path(a.stored_name)
    if not src.exists():
        raise HTTPException(404, "素材文件不存在或已清理")
    ticket_id = _charge_attachment(user, kind="ephemeral", title=(a.filename or a.stored_name))
    try:
        res = _put_ephemeral(src, Path(a.stored_name).suffix)
    except Exception:
        _void_attachment(ticket_id)
        raise
    _settle_attachment(ticket_id)
    return res


@router.post("/assets/import")
def import_asset(body: ImportIn, user: User = Depends(get_current_user)):
    """从下载中心/历史导入一条成品为素材。"""
    if storage.user_asset_count(user.id) >= settings.media_max_per_user:
        raise HTTPException(409, f"素材数量已达上限（{settings.media_max_per_user}），请先删除部分素材")
    asset, err = storage.import_from_task(user.id, body.task_id)
    if err:
        raise HTTPException(409, err)
    return _asset_view(asset)


@router.delete("/assets/{asset_id}")
def delete_asset(asset_id: int, user: User = Depends(get_current_user)):
    if not storage.delete_asset(user.id, asset_id):
        raise HTTPException(404, "素材不存在")
    return {"ok": True}


@router.get("/assets/{asset_id}/preview")
def preview_asset(asset_id: int, token: str = Query(...)):
    """预览/播放素材：token 走 query，便于浏览器 <video> 直取；仅本人可访问。"""
    uid = session_store.resolve(token)
    if not uid:
        raise HTTPException(401, "未授权")
    a = storage.get_asset(uid, asset_id)
    if not a:
        raise HTTPException(404, "素材不存在")
    p = storage.target_path(a.stored_name)
    if not p.exists():
        raise HTTPException(404, "素材文件不存在或已清理")
    media_type = mimetypes.guess_type(a.stored_name)[0] or "video/mp4"
    return FileResponse(p, media_type=media_type, filename=a.filename or a.stored_name)


# ---------- 提取文本(ASR，平台提供) ----------
async def _run_transcribe(job_id: int, path: str) -> None:
    """后台转写：阻塞任务丢到 asr 的单工作线程执行器，事件循环不被卡。"""
    _job_set(job_id, status="running", updated_at=datetime.utcnow())
    loop = asyncio.get_running_loop()
    try:
        text = await loop.run_in_executor(asr.EXECUTOR, asr.transcribe_file, path, None)
    except Exception as e:  # noqa: BLE001
        _job_set(job_id, status="failed", error=str(e)[:250], updated_at=datetime.utcnow())
        return
    _job_set(job_id, status="success", transcript=text, updated_at=datetime.utcnow())


@router.post("/assets/{asset_id}/transcribe")
async def transcribe_asset(asset_id: int, user: User = Depends(get_current_user)):
    """对一条素材提取文本：创建任务并后台异步转写，返回 job_id 供轮询。"""
    ok, reason = asr.available()
    if not ok:
        raise HTTPException(503, reason)
    a = storage.get_asset(user.id, asset_id)
    if not a:
        raise HTTPException(404, "素材不存在")
    if settings.media_max_seconds and a.duration and a.duration > settings.media_max_seconds:
        raise HTTPException(413, f"素材时长 {int(a.duration)}s 超过上限（{settings.media_max_seconds}s）")
    with get_session() as s:
        j = RewriteJob(user_id=user.id, asset_id=asset_id, status="pending")
        s.add(j); s.commit(); s.refresh(j)
        jid = j.id
    asyncio.create_task(_run_transcribe(jid, str(storage.target_path(a.stored_name))))
    return {"job_id": jid, "status": "pending"}


# ---------- 视频转文本（百炼 RunVideoAnalysis，平台提供、平台付费） ----------
# 桌面端「视频转文本」的百炼档走这里：POP（AK/SK 签名）接口无法在客户端安全签名，
# 由服务器持平台 AK/SK 代理转发（见 bailian_video.py）。素材以签名公网直链交给百炼拉取，
# 与方舟/Cowsultants 的桌面 BYOK 直连不同——本接口不收、不碰任何用户 Key。
class BailianTranscribeIn(BaseModel):
    model: str = ""   # 百炼 videoModelId：桌面端档位下拉值或用户自定义；空=服务端默认


async def _run_bailian(job_id: int, video_url: str, model: str) -> None:
    """后台转写：阻塞的提交+轮询丢到 bailian_video 的小线程池，事件循环不被卡。"""
    _job_set(job_id, status="running", updated_at=datetime.utcnow())
    loop = asyncio.get_running_loop()
    try:
        text = await loop.run_in_executor(
            bailian_video.EXECUTOR, bailian_video.transcribe_url, video_url, model or None)
    except Exception as e:  # noqa: BLE001
        _job_set(job_id, status="failed", error=str(e)[:250], updated_at=datetime.utcnow())
        return
    _job_set(job_id, status="success", transcript=text, updated_at=datetime.utcnow())


@router.post("/assets/{asset_id}/transcribe-bailian")
async def transcribe_bailian(asset_id: int, body: BailianTranscribeIn,
                             user: User = Depends(get_current_user)):
    """百炼视频转文本：创建任务并后台异步执行，返回 job_id 供轮询（复用 /jobs/{id}）。

    需素材可被百炼公网拉取：dev(localhost) 拉不到，须 prod 公网 site_domain。
    """
    ok, reason = bailian_video.available()
    if not ok:
        raise HTTPException(503, reason)
    a = storage.get_asset(user.id, asset_id)
    if not a:
        raise HTTPException(404, "素材不存在")
    if settings.media_max_seconds and a.duration and a.duration > settings.media_max_seconds:
        raise HTTPException(413, f"素材时长 {int(a.duration)}s 超过上限（{settings.media_max_seconds}s）")
    if not (settings.site_domain or "").strip() or "localhost" in settings.site_domain:
        raise HTTPException(501, "未配置公网站点域名（site_domain），百炼无法拉取素材")
    # 平台 SK 记账 + 风控：这条链路烧的是平台阿里云 Key（RunVideoAnalysis），被限制/超日限即拒
    from app.core import sk_usage
    with get_session() as s:
        allowed, deny = sk_usage.check_and_record(
            s, user, feature="video_analysis", model=body.model or "bailian-default",
            units=float(a.duration or 0), note=(a.filename or "")[:60], channel="server")
    if not allowed:
        raise HTTPException(429, deny)
    # 直链有效期盖过轮询超时，转写中途不至于失效
    url = _asset_public_url(a.id, ttl=max(7200, settings.bailian_video_poll_timeout + 600))
    with get_session() as s:
        j = RewriteJob(user_id=user.id, asset_id=asset_id, status="pending")
        s.add(j); s.commit(); s.refresh(j)
        jid = j.id
    asyncio.create_task(_run_bailian(jid, url, body.model.strip()))
    return {"job_id": jid, "status": "pending"}


class TranscriptIn(BaseModel):
    text: str = ""


@router.post("/assets/{asset_id}/transcript")
def set_transcript(asset_id: int, body: TranscriptIn, user: User = Depends(get_current_user)):
    """接收客户端本地 ASR（桌面端在用户本机跑 Whisper）产出的转写文本，落一条成功任务。

    提取计算在用户本机完成，服务器不跑 whisper——仅存文本供后续「AI 智能优化」/合成使用。
    """
    a = storage.get_asset(user.id, asset_id)
    if not a:
        raise HTTPException(404, "素材不存在")
    text = (body.text or "").strip()
    if not text:
        raise HTTPException(400, "转写文本为空")
    with get_session() as s:
        j = RewriteJob(user_id=user.id, asset_id=asset_id, status="success",
                       transcript=text, updated_at=datetime.utcnow())
        s.add(j); s.commit(); s.refresh(j)
        return _job_view(j)


# ---------- 合规：视频链接直接提取文案（只出文本、不提供下载） ----------
class TranscribeLinkIn(BaseModel):
    url: str
    platform: str = ""   # 兼容旧客户端；若提供，必须与链接真实域名一致


def _detect_platform(url: str) -> str:
    """共享真实域名识别；未知或停用平台不能回落到其他解析器。"""
    from app.tools import registry
    platform = registry.detect_tool_id(url)
    tool = registry.get_tool(platform) if platform else None
    if not tool or (not tool.get("enabled", True) and not registry.is_svip_only(platform)):
        raise HTTPException(422, "暂不支持该平台链接")
    return platform


def _platform_for_link(url: str, requested: str = "") -> str:
    platform = _detect_platform(url)
    if requested.strip() and requested.strip() != platform:
        raise HTTPException(422, "指定平台与分享链接不一致")
    return platform


def _require_job_platform_allowed(job_id: int, platform: str) -> None:
    """排队任务不能沿用提交时的身份：每次敏感执行都重新读取拥有者。"""
    from app.tools import registry
    if not registry.is_svip_only(platform):
        return
    with get_session() as s:
        job = s.get(RewriteJob, job_id)
        user = s.get(User, job.user_id) if job else None
        if user is None:
            raise HTTPException(403, "当前账号无权处理该链接")
        _require_platform_allowed(s, user, platform)


async def _run_transcribe_link(job_id: int, url: str, platform: str) -> None:
    """后台：解析链接→取视频（临时下载）→本机 ASR 转写→只回写文案。

    合规要点：为提取而新下的视频，转写后即删（不残留可下载文件）；若命中已有下载缓存
    （属正常下载流程的产物）则保留、不误删。整个过程不对客户端暴露任何视频直链。
    """
    _job_set(job_id, status="running", updated_at=datetime.utcnow())
    from app.tools import registry
    from app.pipeline.exporter import export, cached_path
    path = None
    pre_cached = False
    try:
        platform = _platform_for_link(url, platform)
        _require_job_platform_allowed(job_id, platform)
        resolver = registry.get_resolver(platform)
        if not resolver:
            raise RuntimeError("暂不支持该平台链接")
        v = await resolver(url)
        _require_job_platform_allowed(job_id, platform)
        pre_cached = cached_path(v.export_id) is not None
        path = await export(v)
        loop = asyncio.get_running_loop()
        text = await loop.run_in_executor(asr.EXECUTOR, asr.transcribe_file, str(path), None)
    except Exception as e:  # noqa: BLE001
        _job_set(job_id, status="failed", error=str(e)[:250], updated_at=datetime.utcnow())
        return
    finally:
        if path is not None and not pre_cached:
            storage._unlink_quietly(path)   # 仅删本次为提取而新下的文件
    _job_set(job_id, status="success", transcript=text, updated_at=datetime.utcnow())


def _require_member(s, user: User, detail: str) -> None:
    """会员门禁（VIP：会员有效即可）。用于「链接直提采集」类文本解析能力。

    2026-07 起：链接直提文案还原为 VIP 可用（与「上传视频」文本解析同级），不再收紧到 SVIP。
    """
    if user.is_admin:
        return
    from app.core import billing
    if not billing.has_all_vip(s, user.id):
        raise HTTPException(403, "会员已过期或未开通，该功能暂不可用，请先开通会员。")


def _require_platform_allowed(s, user: User, platform: str) -> None:
    """私有平台只接受当前服务端有效 SVIP；旧客户端身份和查询异常均不放行。"""
    from app.tools import registry
    if not registry.is_svip_only(platform):
        return
    from app.core import billing
    try:
        current_user = s.get(User, user.id, populate_existing=True)
        if current_user is not None and billing.user_level(s, current_user) == "svip":
            return
    except Exception:  # 鉴权存储异常不能沿用旧权限
        pass
    raise HTTPException(403, "当前账号无权处理该链接")


@router.post("/transcribe-link")
async def transcribe_link(body: TranscribeLinkIn, user: User = Depends(get_current_user)):
    """视频链接直提文案（会员功能）：服务器解析链接→取视频→本机 ASR 转写，只出文案。

    服务器内部解析链接→取视频→本机 ASR 转写，返回 job_id 供轮询（复用 /jobs/{id}）。
    与「一键下载」区分：本接口只出文案、不落可下载素材、不返回视频直链，也不计存储费。
    权限：**会员（VIP）**——会员有效即可，与「上传视频」文本解析同级；游客/会员过期不可用。
    """
    with get_session() as s:
        _require_member(s, user, "链接直提")
    ok, reason = asr.available()
    if not ok:
        raise HTTPException(503, reason)
    url = (body.url or "").strip()
    if not url:
        raise HTTPException(400, "请粘贴视频链接")
    platform = _platform_for_link(url, body.platform)
    with get_session() as s:
        _require_platform_allowed(s, user, platform)   # 视频号仅 SVIP
        # asset_id=0：链接直提、无素材（不落 MediaAsset，避免产生可预览/可取的视频文件）
        j = RewriteJob(user_id=user.id, asset_id=0, source_url=url[:1024], status="pending")
        s.add(j); s.commit(); s.refresh(j)
        jid = j.id
    asyncio.create_task(_run_transcribe_link(jid, url, platform))
    return {"job_id": jid, "status": "pending"}


# ---------- 合规：用户自己上传视频 → 提取文案（不采集，安全合规） ----------
PARSE_TMP_DIR = settings.media_dir / "parse_tmp"
PARSE_VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".flv", ".ts", ".webm", ".mpg", ".mpeg"}


async def _run_transcribe_file(job_id: int, path) -> None:
    """后台：对用户上传的本机临时视频跑 ASR 转写→只回写文案→用后即删（24h 兜底清理另有 cleanup）。"""
    _job_set(job_id, status="running", updated_at=datetime.utcnow())
    try:
        loop = asyncio.get_running_loop()
        text = await loop.run_in_executor(asr.EXECUTOR, asr.transcribe_file, str(path), None)
    except Exception as e:  # noqa: BLE001
        _job_set(job_id, status="failed", error=str(e)[:250], updated_at=datetime.utcnow())
        return
    finally:
        storage._unlink_quietly(path)   # 转写完即删本机临时视频，不长期留存
    _job_set(job_id, status="success", transcript=text, updated_at=datetime.utcnow())


@router.post("/transcribe-upload")
async def transcribe_upload(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    """文本解析（会员功能）：用户**自己上传视频**→服务端本机 ASR 转写出文案，免费档。

    合规要点：视频由用户自行下载后上传（平台不采集），转写后即删本机临时文件、不落可下载素材、
    不返回视频直链。权限：会员（VIP）有效即可，与链接直提同级（后者另有「视频号仅 SVIP」一条）。
    """
    with get_session() as s:
        from app.core import billing
        if not user.is_admin and not billing.has_all_vip(s, user.id):
            raise HTTPException(403, "文本解析为会员功能，请先开通会员。")
    ok, reason = asr.available()
    if not ok:
        raise HTTPException(503, reason)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in PARSE_VIDEO_EXT:
        raise HTTPException(422, f"不支持的视频类型：{ext or '未知'}（支持 {'/'.join(sorted(PARSE_VIDEO_EXT))}）")

    PARSE_TMP_DIR.mkdir(parents=True, exist_ok=True)
    dest = PARSE_TMP_DIR / f"{secrets.token_hex(16)}{ext}"
    max_bytes = settings.media_max_mb * 1024 * 1024
    size = 0
    try:
        with dest.open("wb") as f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    storage._unlink_quietly(dest)
                    raise HTTPException(413, f"文件超过大小上限（{settings.media_max_mb}MB）")
                f.write(chunk)
    except HTTPException:
        raise
    except OSError as e:
        storage._unlink_quietly(dest)
        raise HTTPException(500, f"保存失败：{e}")
    finally:
        await file.close()
    if size == 0:
        storage._unlink_quietly(dest)
        raise HTTPException(422, "空文件")

    with get_session() as s:
        j = RewriteJob(user_id=user.id, asset_id=0,
                       source_url=(file.filename or "")[:1024], status="pending")
        s.add(j); s.commit(); s.refresh(j)
        jid = j.id
    asyncio.create_task(_run_transcribe_file(jid, dest))
    return {"job_id": jid, "status": "pending"}


@router.post("/transcribe-link/ephemeral-url")
async def transcribe_link_ephemeral_url(body: TranscribeLinkIn,
                                        user: User = Depends(get_current_user)):
    """桌面端「批量视频转文本 · 客户端直连大模型」用：解析链接→取视频→放 OSS 临时区，返回公网直链。

    与 /transcribe-link（服务端本机 faster-whisper 转写）并列的另一路：这里只负责把素材变成一个
    云端可拉取的 24h 公网直链，客户端拿它交第三方云（百炼 fun-asr，自带内置 Key）做语音转文字——
    真正的「转写」在客户端直连大模型完成，服务器不碰 Key、不做转写。
    与「一键下载」区分：不计下载次数/存储费（产物是文案，不是可下载素材）；直链走 configured storage
    CDN、仅供云端临时拉取，到期由 cleanup_exports 清理。返回 {url, name, expires_hours, title}。

    仅处理普通平台。私有平台不能转成撤权后仍可访问的公网附件；有效 SVIP 可使用
    /transcribe-link 在服务器本机提取文本，不返回源视频直链。
    """
    url = (body.url or "").strip()
    if not url:
        raise HTTPException(400, "请粘贴视频链接")
    platform = _platform_for_link(url, body.platform)
    from app.tools import registry
    if registry.is_svip_only(platform):
        raise HTTPException(422, "该链接不支持云端附件处理")
    with get_session() as s:
        _require_member(s, user, "链接直提")
    # 提前拦截「服务器无法给云端提供直链」的部署，报错更明确（否则会卡在 _put_ephemeral 的 501）
    if not _ephemeral_use_mount() and not oss.is_configured():
        raise HTTPException(501, "当前服务器暂不支持把素材提供给云端处理（管理员需配置公网下载域名 "
                                 "download_domain 或 OSS 直传，见 系统设置→应用分发）")
    from app.pipeline.exporter import export
    resolver = registry.get_resolver(platform)
    if not resolver:
        raise HTTPException(422, "暂不支持该平台链接")
    try:
        v = await resolver(url)
        src = await export(v)   # 复用导出缓存：命中则不重复下载
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"解析失败: {e}")
    ticket_id = _charge_attachment(user, kind="transcribe-link", title=v.title)
    try:
        res = _put_ephemeral(src, src.suffix)
    except Exception:
        _void_attachment(ticket_id)
        raise
    _settle_attachment(ticket_id)
    res["title"] = v.title
    return res


@router.get("/link-jobs")
def list_link_jobs(user: User = Depends(get_current_user), limit: int = 50):
    """列出本人「链接直提文本」任务（asset_id=0），供网页「采集任务·提取文本」历史展示。"""
    limit = min(max(limit, 1), 200)
    with get_session() as s:
        rows = s.exec(
            select(RewriteJob).where(RewriteJob.user_id == user.id, RewriteJob.asset_id == 0)
            .order_by(RewriteJob.id.desc()).limit(limit)
        ).all()
        return {"rows": [{"id": j.id, "source_url": j.source_url, "status": j.status,
                          "transcript": j.transcript, "error": j.error,
                          "created_at": str(j.created_at)} for j in rows]}


@router.get("/assets/{asset_id}/public-url")
def asset_public_url(asset_id: int, user: User = Depends(get_current_user)):
    """给素材生成一个公网可拉取的签名直链——供桌面端把它交给云端 ASR 拉取（识别、Key 都在桌面本地）。

    仅返回文件直链，不涉及任何 Key。dev(localhost) 云端拉不到，需 prod 公网 site_domain。
    """
    a = storage.get_asset(user.id, asset_id)
    if not a:
        raise HTTPException(404, "素材不存在")
    if not (settings.site_domain or "").strip() or "localhost" in settings.site_domain \
            or "127.0.0.1" in settings.site_domain:
        raise HTTPException(501, "站点域名（site_domain）非公网地址，云端无法拉取素材")
    return {"url": _asset_public_url(a.id)}


@router.get("/jobs/{job_id}")
def get_job(job_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        j = s.get(RewriteJob, job_id)
        if not j or j.user_id != user.id:
            raise HTTPException(404, "任务不存在")
        return _job_view(j)


# ---------- 素材公网直链（供第三方云 / 桌面直连云拉取素材，仅文件、无 Key） ----------
def _sign_asset(asset_id: int, exp: int) -> str:
    if not settings.secret_key.strip():
        raise HTTPException(503, "Signing is unavailable")
    key = settings.secret_key.encode()
    return hmac.new(key, f"{asset_id}:{exp}".encode(), hashlib.sha256).hexdigest()


def _asset_public_url(asset_id: int, ttl: int = 7200) -> str:
    """给第三方云拉取素材用的签名直链（HMAC+过期），基址取公网 site_domain。

    dev 的 site_domain 是 localhost，云端拉不到——须在 prod（公网域名）才跑得通。
    """
    exp = int(time.time()) + ttl
    base = (settings.site_domain or "").rstrip("/")
    return f"{base}/api/video-rewrite/assets/{asset_id}/source?exp={exp}&sig={_sign_asset(asset_id, exp)}"


@router.get("/assets/{asset_id}/source")
def asset_source(asset_id: int, exp: int = Query(...), sig: str = Query(...)):
    """第三方云据签名直链拉取素材：不需登录态、不泄露 session token，签名+过期双校验。"""
    if exp < int(time.time()):
        raise HTTPException(410, "链接已过期")
    if not hmac.compare_digest(sig, _sign_asset(asset_id, exp)):
        raise HTTPException(403, "签名无效")
    with get_session() as s:
        a = s.get(MediaAsset, asset_id)
        if not a or a.status != "ready":
            raise HTTPException(404, "素材不存在")
        stored_name, filename = a.stored_name, a.filename
    p = storage.target_path(stored_name)
    if not p.exists():
        raise HTTPException(404, "素材文件不存在或已清理")
    media_type = mimetypes.guess_type(stored_name)[0] or "video/mp4"
    return FileResponse(p, media_type=media_type, filename=filename or stored_name)
