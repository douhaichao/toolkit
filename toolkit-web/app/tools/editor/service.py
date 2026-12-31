"""云渲染服务：询价 → 预扣 → 执行 → 落 OSS → 结算 / 失败退款。

对齐既有异步任务做法（UpscaleJob），不引入新中间件。

几条硬约定：
  · **进度是真的**：从 ffmpeg 的 out_time_ms 换算，不做假进度条（design §5）；
  · 失败分类：可重试的（素材没下好、OSS 抖动）自动重试；参数类错误立刻失败并退款；
  · `allow_download` 门禁在**下载接口**判，不在渲染入口判 —— 免费用户也能渲染和在线预览，
    只是不能保存文件（design §5）。
"""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlmodel import Session, func, select

from app.core import public_store
from app.core.billing import BillingError, has_all_vip
from app.core.db import MediaAsset, User, get_session
from app.tools.ai_proxy import pricing
from app.tools.editor import edl as edl_mod
from app.tools.editor.models import (EditProject, EditRenderJob, ProjectStatus,
                                     RenderStatus, RenderWhere)
from app.tools.editor.render import cache as render_cache
from app.tools.editor.render import graph as render_graph
from app.tools.editor.render import plan as render_plan
from app.tools.editor.render.executor import PlanExecutor, RenderError

log = logging.getLogger("editor.service")

MAX_RETRY = 2                  # 仅对可重试错误
RETRY_BACKOFF = (5, 20)        # 秒
_tasks: set = set()            # 持有后台任务引用，防被 GC

# 成片时长上限：云渲染是唯一重成本项，且时长直接决定 CPU 时间与磁盘占用。
# 30 分钟对短视频场景绰绰有余；真要做长片请走桌面本机渲染（零平台成本）。
MAX_RENDER_SECONDS = 1800
DOWNLOAD_TIMEOUT = 180.0            # 拉取生成产物的超时
MAX_ASSET_BYTES = 500 * 1024 ** 2   # 单个素材上限 500MB，防磁盘被打满


def reclaim_stale_jobs() -> int:
    """回收「进程重启前还在跑」的任务。

    渲染任务活在内存里的 asyncio task 中，进程一重启就没了，但库里状态还停在
    PENDING/RUNNING —— 不回收的话这些任务永远卡着，还会一直占用户的并发名额、
    预扣的钱也永远不结算。启动时调用一次。
    """
    from app.core import wallet
    n = 0
    with get_session() as s:
        stale = s.exec(select(EditRenderJob).where(
            EditRenderJob.where == RenderWhere.CLOUD,
            EditRenderJob.status.in_([RenderStatus.PENDING, RenderStatus.RUNNING]))).all()
        for j in stale:
            if j.txn_id and not j.billed:
                try:
                    wallet.refund(s, j.txn_id, reason="服务重启，未完成的渲染已退款")
                except Exception as e:  # noqa: BLE001
                    log.error("回收退款失败 job=%s：%s", j.id, e)
            j.status = RenderStatus.FAILED
            j.stage = "已中断"
            j.error = "服务重启导致渲染中断，费用已退回，请重新提交"
            j.finished_at = datetime.utcnow()
            s.add(j)
            p = s.get(EditProject, j.project_id)
            if p and p.status == ProjectStatus.RENDERING:
                p.status = ProjectStatus.DRAFT
                s.add(p)
            n += 1
        if n:
            s.commit()
            log.warning("回收了 %s 个因重启中断的渲染任务（已退款）", n)
    return n


# ---------------------------------------------------------------- 询价与并发

def quote(duration_seconds: float) -> dict:
    amount, unit_price, minutes = pricing.estimate_render(duration_seconds)
    return {"amount": amount, "unit_price": unit_price, "minutes": minutes,
            "unit": "分钟", "note": "桌面客户端本机渲染不计费"}


def concurrency_limit(session: Session, user: User) -> int:
    """每用户并发渲染上限：会员 2 / 管理员 3。

    非会员那档（1）当前走不到 —— `submit` 已经把免费用户挡在云渲染之外了；
    保留它是为了将来若放开免费档（如限时长的体验额度）不必再改这里。
    """
    if getattr(user, "is_admin", False):
        return 3
    return 2 if has_all_vip(session, user.id) else 1


def running_count(session: Session, user_id: int) -> int:
    return int(session.exec(
        select(func.count(EditRenderJob.id)).where(
            EditRenderJob.user_id == user_id,
            EditRenderJob.where == RenderWhere.CLOUD,
            EditRenderJob.status.in_([RenderStatus.PENDING, RenderStatus.RUNNING]))).one())


# ---------------------------------------------------------------- 素材解析

def resolve_asset(session: Session, user_id: int, asset_id: int) -> str:
    """assetId → 本机可读路径。

    命令计划里只有 assetId（不含任何直链/密钥），真实寻址在这里完成 ——
    云端解析成本地素材目录下的文件，桌面端则由客户端自行解析成本机路径。
    """
    from app.tools.video_rewrite import storage
    a = session.get(MediaAsset, asset_id)
    if a is None or a.user_id != user_id or a.status != "ready":
        raise RenderError(f"素材 {asset_id} 不存在或无权使用")
    p = storage.target_path(a.stored_name)
    if not Path(p).exists():
        raise RenderError(f"素材 {asset_id} 的文件已丢失", retryable=False)
    return str(p)


def ingest_remote_asset(user_id: int, url: str, *, filename: str = "",
                        kind: str = "video") -> dict:
    """把远端产物（AI 生成的画面/配音）下载落地为该用户的素材。

    为什么必须落地：生成服务给的是**临时直链**（DashScope 24 小时失效），
    直接把 URL 存进 EDL 的话，隔天渲染必然找不到素材。
    """
    import httpx

    from app.tools.video_rewrite import storage

    ext = Path(filename or "").suffix or (".mp4" if kind == "video" else ".wav")
    stored = storage.new_stored_name(ext)
    dst = storage.target_path(stored)
    dst.parent.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with httpx.stream("GET", url, timeout=DOWNLOAD_TIMEOUT,
                          follow_redirects=True) as r:
            if r.status_code >= 400:
                raise RenderError(f"下载生成结果失败（HTTP {r.status_code}）")
            with open(dst, "wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    size += len(chunk)
                    if size > MAX_ASSET_BYTES:
                        raise RenderError(
                            f"素材超过 {MAX_ASSET_BYTES // 1024 ** 2}MB 上限")
                    f.write(chunk)
    except RenderError:
        dst.unlink(missing_ok=True)
        raise
    except Exception as e:  # noqa: BLE001
        dst.unlink(missing_ok=True)
        raise RenderError(f"下载生成结果失败：{e}") from e
    if size == 0:
        dst.unlink(missing_ok=True)
        raise RenderError("下载到的生成结果是空文件")

    duration = _probe_duration(dst)
    with get_session() as s:
        a = MediaAsset(user_id=user_id, source="upload",
                       filename=(filename or stored)[:255], stored_name=stored,
                       size=size, duration=duration, status="ready")
        # 扩展列在既有表上是后加的，用 setattr 兼容老库（列缺失时静默跳过）
        for k, v in (("kind", kind), ("source_platform", "ai"),
                     ("license", "user"), ("version", stored)):
            try:
                setattr(a, k, v)
            except Exception:  # noqa: BLE001
                pass
        s.add(a)
        s.commit()
        s.refresh(a)
        return {"id": a.id, "filename": a.filename, "size": a.size,
                "duration": round(a.duration or 0, 3)}


def register_local_asset(user_id: int, data: bytes, *, ext: str, filename: str = "",
                         kind: str = "image") -> int:
    """把服务端自己生成的文件（如数字人插图卡片）登记为该用户的素材，返回 MediaAsset.id。"""
    from app.tools.video_rewrite import storage

    stored = storage.new_stored_name(ext)
    dst = storage.target_path(stored)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)
    with get_session() as s:
        a = MediaAsset(user_id=user_id, source="upload", filename=(filename or stored)[:255],
                       stored_name=stored, size=len(data), duration=0.0, status="ready")
        for k, v in (("kind", kind), ("source_platform", "ai"), ("license", "user"), ("version", stored)):
            try:
                setattr(a, k, v)
            except Exception:  # noqa: BLE001  扩展列在 ORM 上不存在时跳过（同 ingest_remote_asset）
                pass
        s.add(a)
        s.commit()
        s.refresh(a)
        return a.id


def probe_video_size(path: Path) -> Optional[tuple[int, int]]:
    """探测视频宽高。探不到返回 None，调用方用请求里的画幅兜底。"""
    from app.tools.editor.render.executor import ffmpeg_bin
    try:
        out = subprocess.run([ffmpeg_bin(), "-hide_banner", "-i", str(path)],
                             capture_output=True, text=True, timeout=60).stderr
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _probe_duration(path: Path) -> float:
    """探测素材时长。探不到返回 0（上层据此跳过时长夹紧，不瞎猜）。"""
    from app.tools.editor.render.executor import ffmpeg_bin
    try:
        out = subprocess.run(
            [ffmpeg_bin(), "-hide_banner", "-i", str(path)],
            capture_output=True, text=True, timeout=60).stderr
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", out)
        if not m:
            return 0.0
        h, mi, se = int(m.group(1)), int(m.group(2)), float(m.group(3))
        return round(h * 3600 + mi * 60 + se, 3)
    except Exception:  # noqa: BLE001
        return 0.0


STILL_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def still_asset_ids(session: Session, asset_ids: list[int]) -> set[int]:
    """哪些素材是静态图——命令计划要把它们循环成视频流，淡入/运动才动得起来。

    按落盘文件扩展名判：MediaAsset 的 kind 是后补的扩展列，ORM 模型上没有这个字段，
    ingest 时 setattr 写不进去，不可靠；文件扩展名是落盘时就定死的。
    """
    if not asset_ids:
        return set()
    rows = session.exec(select(MediaAsset).where(MediaAsset.id.in_(asset_ids))).all()
    return {a.id for a in rows if Path(a.stored_name or "").suffix.lower() in STILL_EXTS}


def asset_versions(session: Session, asset_ids: list[int]) -> dict[int, str]:
    """素材版本表，喂给段哈希 —— 换了文件即便参数没变也必须重渲。"""
    if not asset_ids:
        return {}
    rows = session.exec(select(MediaAsset).where(MediaAsset.id.in_(asset_ids))).all()
    return {a.id: (getattr(a, "version", "") or a.stored_name or str(a.size)) for a in rows}


# ---------------------------------------------------------------- 提交

def submit(session: Session, user: User, project: EditProject, *,
           target: Optional[dict] = None) -> EditRenderJob:
    """建渲染任务并预扣。余额不足 / 超并发直接抛，不建任务。"""
    from app.core import wallet

    edl = edl_mod.parse(project.edl or "{}")
    if edl.has_placeholder():
        raise RenderError("时间轴上还有没填素材的空槽位，先补齐再导出")
    try:
        g = render_graph.build(edl)
    except render_graph.GraphError as e:
        raise RenderError(str(e)) from e
    if not g.segments:
        raise RenderError("时间轴上没有任何画面内容")
    if g.duration > MAX_RENDER_SECONDS:
        raise RenderError(
            f"成片时长 {int(g.duration)} 秒超出云渲染上限（{MAX_RENDER_SECONDS // 60} 分钟）。"
            "长片请用桌面客户端本机渲染，不限时长且不计费")

    # 云渲染要真金白银烧服务器 CPU，只对会员开放；免费用户走桌面本机渲染（零平台成本）。
    # 注意与下载门禁的分工：这里挡的是「用不用云端算力」，下载接口挡的是「能不能保存成片」。
    if not getattr(user, "is_admin", False) and not has_all_vip(session, user.id):
        raise RenderError(
            "云端导出需开通会员。未开通可以用桌面客户端本机渲染 —— 不限时长、不计费")

    limit = concurrency_limit(session, user)
    if running_count(session, user.id) >= limit:
        raise RenderError(f"你已有 {limit} 个渲染任务在跑，等它跑完再提交")

    q = quote(g.duration)
    job = EditRenderJob(
        project_id=project.id, user_id=user.id,
        edl_snapshot=edl_mod.dump_json(edl), target=target or edl.canvas.model_dump(),
        where=RenderWhere.CLOUD, status=RenderStatus.PENDING,
        duration=g.duration, cost=q["amount"], stage="排队中")
    try:
        txn = wallet.pre_consume(session, user.id, biz="cloud_render",
                                 model="cloud-render",
                                 title=f"云端成片导出 · {q['minutes']}分钟",
                                 amount=q["amount"], channel="web")
    except BillingError as e:
        raise RenderError(str(e)) from e
    job.txn_id = txn.id
    session.add(job)
    project.status = ProjectStatus.RENDERING
    session.add(project)
    session.commit()
    session.refresh(job)
    wallet.bind_task(session, txn.id, f"render:{job.id}")
    return job


def start_background(job_id: int) -> None:
    """把渲染丢到后台跑。

    调用方必须在事件循环里（async 端点）；万一不是，这里不能静默失败 ——
    钱已经预扣了，任务却没起来，用户就是白扣一笔。所以起不来立刻退款并置为失败。
    """
    try:
        task = asyncio.create_task(_run_job(job_id))
    except RuntimeError as e:      # 没有运行中的事件循环
        log.error("渲染任务无法启动 job=%s：%s", job_id, e)
        _fail_and_refund(job_id, f"任务未能启动：{e}")
        raise RenderError("渲染任务启动失败，费用已退回，请重试") from e
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


def _fail_and_refund(job_id: int, reason: str) -> None:
    """把任务置失败并退回预扣 —— 任何「预扣成功但没跑成」的路径都要走这里。

    `billed` 是那道保险：成片已经交付（settle 过）就绝不能再退钱。
    否则「渲染成功但收尾时抛了个异常」会既给了用户成片又把钱退了 —— 平台净亏。
    """
    from app.core import wallet
    with get_session() as s:
        j = s.get(EditRenderJob, job_id)
        if not j:
            return
        if j.status == RenderStatus.DONE and j.billed:
            log.warning("job=%s 已交付并结算，忽略失败回滚请求：%s", job_id, reason[:80])
            return
        if j.txn_id and not j.billed:
            try:
                wallet.refund(s, j.txn_id, reason=reason[:150])
            except Exception as e:  # noqa: BLE001  退款失败不能再抛，否则错误被掩盖
                log.error("退款失败 job=%s txn=%s：%s", job_id, j.txn_id, e)
        j.status = RenderStatus.FAILED
        j.stage = "失败"
        j.error = reason[:2000]
        j.finished_at = datetime.utcnow()
        s.add(j)
        p = s.get(EditProject, j.project_id)
        if p and p.status == ProjectStatus.RENDERING:
            p.status = ProjectStatus.DRAFT
            s.add(p)
        s.commit()


# ---------------------------------------------------------------- 执行

def _set(job_id: int, **fields) -> None:
    with get_session() as s:
        j = s.get(EditRenderJob, job_id)
        if not j:
            return
        for k, v in fields.items():
            setattr(j, k, v)
        j.updated_at = datetime.utcnow()
        s.add(j)
        s.commit()


async def _run_job(job_id: int) -> None:
    """跑一个渲染任务。失败按可重试性决定重试，最终失败一定退款。

    整个函数体裹在 try 里：**前置读库那几行也可能抛**（连接断了、任务被删了），
    那时任务已建、钱已预扣，若异常直接逃逸到 asyncio task 上就没人接管 ——
    任务永远停在 PENDING、钱永远卡在 pending。
    """
    try:
        await _run_job_inner(job_id)
    except Exception as e:  # noqa: BLE001  兜底：绝不让异常静默逃逸到 task
        log.exception("渲染任务异常退出 job=%s", job_id)
        _fail_and_refund(job_id, f"渲染任务异常退出：{e}")


async def _run_job_inner(job_id: int) -> None:
    from app.core import wallet

    with get_session() as s:
        job = s.get(EditRenderJob, job_id)
        if not job or job.status != RenderStatus.PENDING:
            return
        user_id, snapshot, txn_id = job.user_id, job.edl_snapshot, job.txn_id
    _set(job_id, status=RenderStatus.RUNNING, stage="准备素材",
         started_at=datetime.utcnow())

    last_err: Optional[Exception] = None
    for attempt in range(MAX_RETRY + 1):
        try:
            loop = asyncio.get_running_loop()
            out, dur = await loop.run_in_executor(
                None, _render_once, job_id, user_id, snapshot)
            # 发布也必须丢线程池：读整片进内存 + 全量 sha256 + 上传都是重活，
            # 30 分钟成片动辄几百 MB~1G，直接在事件循环上跑会让**整个 FastAPI 进程**
            # 停止响应几十秒到数分钟（单 worker），健康检查超时还会被编排系统重启容器。
            saved = await loop.run_in_executor(None, _publish, out, job_id, user_id)
            with get_session() as s:
                j = s.get(EditRenderJob, job_id)
                if j:
                    j.status = RenderStatus.DONE
                    j.progress = 1.0
                    j.stage = "完成"
                    j.output_url = saved["url"]
                    j.output_size = saved["size"]
                    j.duration = dur
                    j.finished_at = datetime.utcnow()
                    j.billed = True
                    s.add(j)
                    p = s.get(EditProject, j.project_id)
                    if p:
                        p.status = ProjectStatus.DONE
                        s.add(p)
                    s.commit()
                if txn_id:
                    wallet.settle(s, txn_id)
            log.info("渲染完成 job=%s → %s", job_id, saved["url"])
            return
        except RenderError as e:
            last_err = e
            if not e.retryable or attempt >= MAX_RETRY:
                break
            wait = RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)]
            _set(job_id, stage=f"出错重试中（{attempt + 1}/{MAX_RETRY}）")
            log.warning("渲染可重试失败 job=%s：%s（%ss 后重试）", job_id, e, wait)
            await asyncio.sleep(wait)
        except Exception as e:  # noqa: BLE001
            last_err = e
            break

    msg = str(last_err or "未知错误")[:2000]
    # 走统一的失败+退款路径：它会判 billed（成片已交付就不能再退钱）、
    # 会捕获退款异常（否则 txn 永久 pending），不要在这里另写一份。
    _fail_and_refund(job_id, f"渲染失败：{msg}")
    log.error("渲染失败 job=%s：%s", job_id, msg)


def _render_once(job_id: int, user_id: int, snapshot: str) -> tuple[Path, float]:
    """同步渲染（跑在线程池里，别阻塞事件循环）。"""
    edl = edl_mod.parse(snapshot or "{}")
    g = render_graph.build(edl)
    with get_session() as s:
        versions = asset_versions(s, g.asset_ids())
        stills = still_asset_ids(s, g.asset_ids())
        try:
            pl = render_plan.build_plan(g, asset_versions=versions, still_assets=stills)
        except render_plan.PlanError as e:
            raise RenderError(str(e)) from e
        try:
            render_plan.assert_no_secrets(pl)
        except render_plan.PlanSecurityError as e:
            # 转成 RenderError，让 _run_job 走统一的失败+退款路径（而不是裸异常跳出）
            raise RenderError(f"命令计划安全校验未通过：{e}") from e
        resolved = {aid: resolve_asset(s, user_id, aid) for aid in g.asset_ids()}

    # 工作目录放缓存目录下的 _work（绝对路径），别落到进程 cwd —— 那多半是项目根目录
    workdir = render_cache.cache_dir() / "_work" / f"job{job_id}_{int(time.time())}"
    last_report = [0.0]

    def on_progress(ratio: float, stage: str) -> None:
        # 进度写库限流：ffmpeg 每秒吐好几行，不限流会把库写爆
        now = time.time()
        if now - last_report[0] >= 1.0 or ratio >= 1.0:
            last_report[0] = now
            _set(job_id, progress=round(ratio, 4), stage=stage)

    try:
        out = PlanExecutor(pl, workdir, asset_resolver=lambda a: resolved[a],
                           on_progress=on_progress,
                           cache_lookup=render_cache.lookup,
                           cache_store=render_cache.store).run()
        # 成片放独立子目录：缓存清理只扫顶层 *.mp4，放顶层会被当过期段误删
        outdir = render_cache.cache_dir() / "_out"
        outdir.mkdir(parents=True, exist_ok=True)
        keep = outdir / f"final_{job_id}.mp4"
        shutil.copyfile(out, keep)
        return keep, g.duration
    finally:
        shutil.rmtree(workdir, ignore_errors=True)     # 中间产物即用即清


def _publish(path: Path, job_id: int, user_id: int) -> dict:
    """成片落公网存储。

    key 必须**带用户维度 + 不可枚举的随机段**：这个桶是公网直读的，
    曾经用 `render/{job_id}.mp4`（自增主键），任何人遍历整数就能把全平台用户的成片
    全部拉走 —— 下载接口那道 SVIP 门禁等于形同虚设。对齐 broadcast/voice_library
    既有做法（都带了 str(user.id) 分段），并额外加随机段防猜。
    """
    import secrets

    key = f"{job_id}_{secrets.token_hex(8)}.mp4"
    try:
        saved = public_store.save_bytes(path.read_bytes(), "xiats", "render",
                                        str(user_id), key)
    finally:
        # 上传成功或失败都要删本地临时成片：只在成功路径删的话，
        # 每次上传失败都会在 _out/ 留一个几百 MB 的文件，最终把磁盘占满
        try:
            path.unlink()
        except OSError:
            pass
    return {"url": saved["url"], "size": saved["size"]}
