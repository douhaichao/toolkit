"""视频去水印接口（/api/video-watermark/*）：IMS 智能擦除，仅代理模式。

流程（与视频超清同构，复用同一个上海中转桶）：
  presign  → 前端/桌面拿 OSS 预签名 PUT 直链，把源视频直传（不经服务器中转）
  start    → ffprobe 探时长 → 按分钟报价 → 钱包预扣 → 提交 IMS 擦除任务
  jobs/{id}→ 轮询；成功转存成片到自有 OSS 并结算，失败原路退款

⚠️ 无 CYOK：IMS 额度来自平台采购的资源包，用户拿自己的 Key 也跑不了（见 ims.py）。
   start 不接受任何用户 AK/SK 字段。
"""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from app.core import settings_store as store
from app.core import wallet
from app.core.auth import get_current_user
from app.core.billing import BillingError
from app.core.config import settings
from app.core.i18n import translate
from app.core.db import User, WatermarkJob, get_session
from app.tools.ai_proxy import pricing
from app.tools.video_upscale import oss_sh
from app.tools.video_watermark import ims

log = logging.getLogger("video_watermark")
router = APIRouter(prefix="/api/video-watermark", tags=["video-watermark"])

ALLOWED_EXT = {".mp4", ".mov", ".m4v"}
SOURCE_PREFIX = "watermark/source/"
OUT_PREFIX = "watermark/erased/"
MAX_MB = 500
MAX_MINUTES = 30          # 单次上限，防一个超长视频吃光资源包


def _job_out(j: WatermarkJob) -> dict:
    try:
        regions = json.loads(j.regions or "[]")
    except (TypeError, ValueError):
        regions = []
    return {"id": j.id, "filename": j.filename, "size": j.size,
            "duration": round(j.duration, 1), "minutes": j.minutes,
            "mode": j.mode, "mode_label": ims.MODE_LABEL.get(j.mode, j.mode),
            "regions": regions, "status": j.status, "stage": j.stage,
            "video_url": j.video_url, "cost": round(j.cost or 0.0, 2),
            "error": translate(j.error), "created_at": str(j.created_at)}


def _own(s, user: User, job_id: int) -> WatermarkJob:
    j = s.get(WatermarkJob, job_id)
    if not j or j.user_id != user.id:
        raise HTTPException(404, "任务不存在")
    return j


@router.get("/quota")
def quota(user: User = Depends(get_current_user)):
    """功能可用性 + 计价口径 + 当前余额：页面据此决定是否禁用提交。"""
    ok, user_msg, admin_detail = ims.availability()
    table = pricing.price_table()["video-watermark"]
    with get_session() as s:
        u = s.get(User, user.id)
        bal = wallet.total_balance(u)
    return {"enabled": ok and oss_sh.is_configured(),
            "reason": "" if ok else user_msg,
            # 排查详情只给管理员：普通用户（尤其是装了客户端的终端用户）不该看到服务端内部状态
            "admin_detail": admin_detail if (user.is_admin and not ok) else "",
            "oss_ready": oss_sh.is_configured(),
            "price_per_minute": table["price"], "unit": "分钟",
            "price_per_minute_audio": pricing.price_table()["media-audio"]["price"],
            "toolbox": ims.list_toolbox(),
            "max_mb": MAX_MB, "max_minutes": MAX_MINUTES,
            "allowed_ext": sorted(ALLOWED_EXT),
            "modes": [{"key": k, "label": v} for k, v in ims.MODE_LABEL.items()],
            "balance": bal,
            "cyok_supported": False}


@router.get("/jobs")
def list_jobs(limit: int = 20, offset: int = 0, user: User = Depends(get_current_user)):
    limit = min(max(int(limit or 20), 1), 100)
    with get_session() as s:
        rows = s.exec(select(WatermarkJob).where(WatermarkJob.user_id == user.id)
                      .order_by(WatermarkJob.id.desc())
                      .offset(max(int(offset or 0), 0)).limit(limit)).all()
        return {"rows": [_job_out(j) for j in rows]}


class PresignIn(BaseModel):
    filename: str = ""
    size: int = 0


@router.post("/presign")
def presign(body: PresignIn, user: User = Depends(get_current_user)):
    """签发上海 OSS 预签名 PUT 直链并建任务；客户端直传后再调 /jobs/{id}/start。"""
    ok, reason = ims.available()
    if not ok:
        raise HTTPException(503, reason)
    if not oss_sh.is_configured():
        raise HTTPException(501, ims.USER_UNAVAILABLE_MSG)   # 不向用户暴露「中转 OSS 未配置」等内部状态
    ext = Path(body.filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        raise HTTPException(422, f"不支持的文件类型：{ext or '未知'}（支持 {'/'.join(sorted(ALLOWED_EXT))}）")
    if body.size and body.size > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"文件超过大小上限（{MAX_MB}MB）")

    tag = secrets.token_hex(12)
    source_key = f"{SOURCE_PREFIX}{tag}{ext}"
    try:
        put_url = oss_sh.presign_put(source_key, expires=1800)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"签发直传链接失败：{str(e)[:200]}") from e
    with get_session() as s:
        j = WatermarkJob(user_id=user.id, filename=(body.filename or f"{tag}{ext}")[:255],
                         size=int(body.size or 0), source_key=source_key,
                         status="pending", stage="uploaded")
        s.add(j); s.commit(); s.refresh(j)
        return {"id": j.id, "put_url": put_url, "source_key": source_key}


def _probe_seconds(source_key: str) -> float:
    """ffprobe 探测 OSS 源视频时长（秒）；失败返回 0（上层据此拒绝，不瞎计费）。"""
    import subprocess
    try:
        url = oss_sh.signed_get_url(source_key, expires=1800)
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", url],
            capture_output=True, text=True, timeout=90)
        return float((out.stdout or "0").strip() or 0)
    except Exception:  # noqa: BLE001
        return 0.0


class StartIn(BaseModel):
    mode: str = "text"                 # 功能 kind，见 ims.FUNCTIONS（text/logo/h2v/demix/…）
    regions: list = []                 # 归一化框选 [[x,y,w,h],…]（0~1）；仅擦除类生效
    time_range: list = []              # [起始秒, 结束秒]；空=整片
    extra: dict = {}                   # 功能专属参数（如 Cover 的 Model、美颜的 beauty_params）
    note: str = ""


def _clean_regions(raw: list) -> list:
    """框选区域白名单+夹紧：只认 4 个 0~1 的数，最多 4 个区域，宽高必须 >0。"""
    out = []
    for r in (raw or [])[:4]:
        try:
            x, y, w, h = (min(max(float(v), 0.0), 1.0) for v in list(r)[:4])
        except (TypeError, ValueError):
            continue
        if w <= 0 or h <= 0:
            continue
        w = min(w, 1.0 - x)
        h = min(h, 1.0 - y)
        if w > 0 and h > 0:
            out.append([round(x, 4), round(y, 4), round(w, 4), round(h, 4)])
    return out


def _clean_time(raw: list, dur: float) -> list:
    """时间段夹紧到 [0, 时长] 且 start < end；非法/缺省返回 []（=整片处理）。"""
    try:
        a, b = float(raw[0]), float(raw[1])
    except (TypeError, ValueError, IndexError):
        return []
    a = min(max(a, 0.0), dur)
    b = min(max(b, 0.0), dur)
    if b - a < 0.5:          # 太短没意义，按整片处理
        return []
    return [round(a, 2), round(b, 2)]


@router.post("/jobs/{job_id}/start")
async def start_job(job_id: int, body: StartIn, user: User = Depends(get_current_user)):
    """启动擦除：探时长 → 按分钟预扣 → 提交 IMS。仅代理模式，不接受任何用户 AK/SK。"""
    ok, reason = ims.available()
    if not ok:
        raise HTTPException(503, reason)
    mode = (body.mode or "text").strip()
    if mode not in ims.FUNCTIONS:
        raise HTTPException(400, f"未知处理功能：{mode}")
    cat = ims.kind_cat(mode)
    regions = _clean_regions(body.regions)

    with get_session() as s:
        j = _own(s, user, job_id)
        if j.status not in ("pending", "failed"):
            raise HTTPException(409, "该任务已在处理或已完成")
        source_key = j.source_key

    # 直传是否成功 + 真实大小（以服务端 HEAD 为准，防伪造）
    try:
        size = oss_sh.head_size(source_key)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"未取到已上传的源视频，请重新上传：{str(e)[:120]}") from e
    if size > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"文件超过大小上限（{MAX_MB}MB）")

    dur = await asyncio.get_running_loop().run_in_executor(ims.EXECUTOR, _probe_seconds, source_key)
    if dur <= 0:
        raise HTTPException(422, "无法确定视频时长（文件可能损坏或非标准 MP4），请换个文件重试")
    cost, per_min, minutes = pricing.estimate_media(dur, cat)
    if minutes > MAX_MINUTES:
        raise HTTPException(413, f"视频过长（{minutes} 分钟），单次最多 {MAX_MINUTES} 分钟，请先裁剪")

    trange = _clean_time(body.time_range, dur)
    out_key = f"{OUT_PREFIX}{secrets.token_hex(12)}.mp4"
    with get_session() as s:
        j = _own(s, user, job_id)
        try:
            txn = wallet.pre_consume(
                s, user.id, biz="video_watermark", model="ims-erase",
                title=f"{ims.MODE_LABEL[mode]} · {minutes}分钟",
                amount=cost, note=(body.note or j.filename)[:200])
        except BillingError as e:
            raise HTTPException(e.code, e.message) from e
        j.mode, j.regions = mode, json.dumps(regions, ensure_ascii=False)
        j.duration, j.minutes, j.size = dur, minutes, size
        j.cost, j.txn_id = cost, txn.id
        j.status, j.stage, j.error = "running", "erasing", ""
        j.video_url = ""
        s.add(j); s.commit()

    bucket = store.get_str("resolution_oss_bucket", settings.resolution_oss_bucket).strip()
    src = f"oss://{bucket}/{source_key}"
    dst = f"oss://{bucket}/{out_key}"

    async def _run():
        loop = asyncio.get_running_loop()
        try:
            url = await loop.run_in_executor(
                ims.EXECUTOR, ims.erase, src, dst, mode, regions, trange,
                dict(body.extra or {}))
            # IMS 直接写到我们自己的桶，签个下载链接即可（无需再转存）
            final = oss_sh.signed_get_url(out_key, expires=6 * 3600) if url.startswith("oss://") else url
            with get_session() as s2:
                jj = s2.get(WatermarkJob, job_id)
                if jj:
                    jj.status, jj.stage, jj.video_url = "success", "done", final
                    s2.add(jj); s2.commit()
                    wallet.settle(s2, jj.txn_id)
        except Exception as e:  # noqa: BLE001
            log.warning("擦除失败 job=%s：%s", job_id, e, exc_info=True)
            with get_session() as s2:
                jj = s2.get(WatermarkJob, job_id)
                if jj:
                    jj.status, jj.error = "failed", str(e)[:500]
                    s2.add(jj); s2.commit()
                    wallet.refund(s2, jj.txn_id, reason=str(e)[:200])

    asyncio.create_task(_run())
    with get_session() as s:
        u = s.get(User, user.id)
        return {"id": job_id, "cost": cost, "minutes": minutes, "price_per_minute": per_min,
                "duration": round(dur, 1), "total_balance": wallet.total_balance(u)}


@router.get("/jobs/{job_id}")
def get_job(job_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        j = _own(s, user, job_id)
        u = s.get(User, user.id)
        out = _job_out(j)
        out["total_balance"] = wallet.total_balance(u)
        return out


@router.delete("/jobs/{job_id}")
def delete_job(job_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        j = _own(s, user, job_id)
        if j.status == "running":
            raise HTTPException(409, "任务处理中，暂不能删除")
        s.delete(j); s.commit()
        return {"ok": True}
