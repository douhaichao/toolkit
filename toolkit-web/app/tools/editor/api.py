"""剪辑器接口，前缀 `/api/v1/editor`（design §7）。

三端共用这一套：Web/APP 走云渲染，桌面拉 `ffmpeg-plan` 在本机渲染后回报。
命令计划不含密钥、可公开下发（下发前过 `assert_no_secrets`）。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import select

from app.core.auth import get_current_user
from app.core.billing import user_level
from app.core.db import User, get_session
from app.tools.editor import edl as edl_mod
from app.tools.editor import one_tap, service, skeleton
from app.tools.editor.models import (EditProject, EditRenderJob, ProjectStatus,
                                     RenderStatus, RenderWhere)
from app.tools.editor.render import graph as render_graph
from app.tools.editor.render import plan as render_plan
from app.tools.editor.render.executor import RenderError

log = logging.getLogger("editor.api")
router = APIRouter(prefix="/api/v1/editor", tags=["editor"])

MAX_EDL_BYTES = 2 * 1024 * 1024      # 单份 EDL 上限 2MB（长片多轨也够用，防打爆库写）


def ok(data: Any = None, message: str = "success") -> dict:
    return {"code": 0, "message": message, "data": data if data is not None else {}}


def _own(session, project_id: int, user: User) -> EditProject:
    p = session.get(EditProject, project_id)
    if not p or p.user_id != user.id or p.deleted_at is not None:
        raise HTTPException(404, "工程不存在")
    return p


def _project_out(p: EditProject, with_edl: bool = False) -> dict:
    out = {"id": p.id, "title": p.title, "rev": p.rev, "status": p.status,
           "duration": round(p.duration or 0, 3), "cover_url": p.cover_url,
           "source": p.source, "script_id": p.script_id,
           "created_at": str(p.created_at), "updated_at": str(p.updated_at)}
    if with_edl:
        out["edl"] = p.edl or ""
    return out


def _job_out(j: EditRenderJob, *, with_url: bool = False) -> dict:
    """渲染任务出参。

    `output_url` 默认**不返回** —— 那是公网直读地址，列表里直接给出去的话，
    下载接口那道会员门禁就白设了（用户看一眼列表就能拿走链接）。
    只有通过 `/renders/{id}/download`（门禁内）才发放。
    """
    out = {"id": j.id, "project_id": j.project_id, "status": j.status,
           "where": j.where, "progress": round(j.progress or 0, 4), "stage": j.stage,
           "has_output": bool(j.output_url), "output_size": j.output_size,
           "duration": round(j.duration or 0, 3), "cost": round(j.cost or 0, 2),
           "error": j.error, "created_at": str(j.created_at),
           "finished_at": str(j.finished_at or "")}
    if with_url:
        out["output_url"] = j.output_url
    return out


def _apply_edl(p: EditProject, edl_text: str) -> None:
    """校验 EDL 并回填派生字段（时长/封面点）。校验失败抛 400，消息面向用户。"""
    if len(edl_text.encode("utf-8")) > MAX_EDL_BYTES:
        raise HTTPException(413, "工程数据过大，请拆分或减少轨道")
    try:
        e = edl_mod.parse(edl_text)
    except edl_mod.EdlError as ex:
        raise HTTPException(400, f"时间轴数据有误：{ex}") from ex
    p.edl = edl_mod.dump_json(e)
    p.duration = e.computed_duration()


# ---------------------------------------------------------------- 工程

class CreateIn(BaseModel):
    title: str = ""
    edl: Optional[str] = None


@router.post("/projects")
def create_project(body: CreateIn, user: User = Depends(get_current_user)):
    with get_session() as s:
        p = EditProject(user_id=user.id,
                        title=(body.title or "").strip()[:255] or "未命名工程",
                        source="manual")
        _apply_edl(p, body.edl or edl_mod.dump_json(edl_mod.parse({"version": 1})))
        s.add(p)
        s.commit()
        s.refresh(p)
        return ok({"project": _project_out(p, with_edl=True)})


class FromScriptIn(BaseModel):
    ad_project_id: Optional[int] = None      # 广告工坊工程
    storyboard: Optional[list] = None        # 或直接给分镜数组
    title: str = ""
    canvas: Optional[dict] = None


@router.post("/projects/from-script")
def create_from_script(body: FromScriptIn, user: User = Depends(get_current_user)):
    """从分镜初始化骨架：每镜一个空占位槽 + 对齐的字幕轨，用户只需往槽里填素材。"""
    with get_session() as s:
        title = (body.title or "").strip()[:255]
        meta: dict = {}
        if body.ad_project_id:
            from app.tools.ad_studio.models import AdProject
            ap = s.get(AdProject, body.ad_project_id)
            if not ap or ap.user_id != user.id:
                raise HTTPException(404, "广告工程不存在")
            try:
                e = skeleton.from_ad_project(ap)
            except skeleton.SkeletonError as ex:
                raise HTTPException(400, str(ex)) from ex
            title = title or (ap.project_name or "广告成片")
            meta = {"adProjectId": ap.id}
        elif body.storyboard:
            try:
                e = skeleton.from_storyboard(body.storyboard, canvas=body.canvas)
            except skeleton.SkeletonError as ex:
                raise HTTPException(400, str(ex)) from ex
        else:
            raise HTTPException(400, "请提供广告工程 id 或分镜数据")

        p = EditProject(user_id=user.id, title=title or "未命名工程",
                        source="ad_studio" if body.ad_project_id else "script",
                        script_id=body.ad_project_id)
        _apply_edl(p, edl_mod.dump_json(e))
        s.add(p)
        s.commit()
        s.refresh(p)
        return ok({"project": _project_out(p, with_edl=True), "meta": meta},
                  "已按分镜生成时间轴骨架，填入素材即可导出")


@router.get("/projects")
def list_projects(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                  user: User = Depends(get_current_user)):
    with get_session() as s:
        rows = s.exec(select(EditProject)
                      .where(EditProject.user_id == user.id,
                             EditProject.deleted_at == None)      # noqa: E711
                      .order_by(EditProject.updated_at.desc())
                      .offset(offset).limit(limit)).all()
        return ok({"projects": [_project_out(p) for p in rows]})


@router.get("/projects/{project_id}")
def get_project(project_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        return ok({"project": _project_out(_own(s, project_id, user), with_edl=True)})


class SaveIn(BaseModel):
    edl: str
    rev: int
    title: Optional[str] = None


@router.put("/projects/{project_id}")
def save_project(project_id: int, body: SaveIn, user: User = Depends(get_current_user)):
    """保存 EDL。`rev` 乐观锁：多端同时编辑时后到者 409 + 附服务端最新版。

    首版不做自动合并 —— 合并时间轴是个大坑，宁可让用户明确知道被别处改过。
    """
    with get_session() as s:
        p = _own(s, project_id, user)
        if body.rev != p.rev:
            raise HTTPException(409, {
                "message": f"这个工程在别处被修改过（服务端版本 {p.rev}，你的 {body.rev}），"
                           "请刷新后重试，避免覆盖对方的改动",
                "server_rev": p.rev,
                "server_edl": p.edl or "",
            })
        if body.title is not None:
            p.title = body.title.strip()[:255] or p.title
        _apply_edl(p, body.edl)
        p.rev += 1
        p.updated_at = datetime.utcnow()
        s.add(p)
        s.commit()
        s.refresh(p)
        return ok({"project": _project_out(p)}, "已保存")


@router.delete("/projects/{project_id}")
def delete_project(project_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        p = _own(s, project_id, user)
        p.deleted_at = datetime.utcnow()
        s.add(p)
        s.commit()
        return ok({"ok": True}, "已删除")


# ---------------------------------------------------------------- 素材填槽

class AttachIn(BaseModel):
    """把一段外部产物（AI 生成的画面 / 配音）落地成素材并填进指定槽位。

    生成本身走既有的 `/api/proxy/gen/submit` + `/proxy/gen/tasks/{ref}`（那里已有
    报价/预扣/失败退款的完整闭环），这里**只负责落地与填槽**，不重复实现一套计费。
    """
    track_id: str
    clip_id: str
    url: str                      # 生成产物的临时直链（DashScope 24h 有效）
    filename: str = ""
    kind: str = "video"           # video / audio


@router.post("/projects/{project_id}/attach")
def attach_asset(project_id: int, body: AttachIn,
                 user: User = Depends(get_current_user)):
    """下载产物 → 注册为素材 → 写回 EDL 槽位。

    临时直链 24 小时后就失效，必须当场落地成自有素材，否则第二天渲染必然失败。
    """
    url = (body.url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "缺少有效的产物直链")

    with get_session() as s:
        p = _own(s, project_id, user)
        try:
            e = edl_mod.parse(p.edl or "{}")
        except edl_mod.EdlError as ex:
            raise HTTPException(400, f"时间轴数据有误：{ex}") from ex
        track = next((t for t in e.tracks if t.id == body.track_id), None)
        if track is None:
            raise HTTPException(404, f"轨道 {body.track_id} 不存在")
        clip = next((c for c in track.clips if c.id == body.clip_id), None)
        if clip is None:
            raise HTTPException(404, f"片段 {body.clip_id} 不存在")

    try:
        asset = service.ingest_remote_asset(
            user.id, url, filename=body.filename or f"{body.clip_id}.mp4",
            kind=body.kind)
    except RenderError as ex:
        raise HTTPException(502, str(ex)) from ex

    warn = ""
    with get_session() as s:
        p = _own(s, project_id, user)
        e = edl_mod.parse(p.edl or "{}")
        track = next(t for t in e.tracks if t.id == body.track_id)
        clip = next(c for c in track.clips if c.id == body.clip_id)
        clip.assetId = asset["id"]
        # 按素材真实时长夹紧取材区间：槽位比素材长会渲出黑屏尾巴（t2v 固定 5 秒，
        # 而分镜可能排了 6 秒，这种不匹配必须当场说清楚，别等到成片才发现）
        dur = float(asset.get("duration") or 0)
        if dur > 0 and clip.out > dur:
            need = round(clip.out - clip.in_, 2)
            clip.out = round(min(clip.out, dur), 3)
            if clip.out <= clip.in_:
                clip.in_ = 0.0
                clip.out = round(dur, 3)
            warn = (f"素材只有 {dur:.1f} 秒，短于该镜需要的 {need:.1f} 秒，"
                    "已按素材时长截短；如需铺满请缩短该镜或换更长的素材")
        _apply_edl(p, edl_mod.dump_json(e))
        p.rev += 1
        p.updated_at = datetime.utcnow()
        s.add(p)
        s.commit()
        s.refresh(p)
        return ok({"project": _project_out(p, with_edl=True), "asset": asset,
                   "warning": warn}, warn or "素材已填入")


# ---------------------------------------------------------------- 命令计划

@router.get("/projects/{project_id}/ffmpeg-plan")
def ffmpeg_plan(project_id: int, user: User = Depends(get_current_user)):
    """下发命令计划供桌面本机渲染。

    桌面端**不自己拼 ffmpeg 参数** —— 两套渲染逻辑长期必然漂移。计划里只有 assetId
    占位，真实路径由桌面自行解析；下发前断言不含密钥。
    """
    with get_session() as s:
        p = _own(s, project_id, user)
        try:
            e = edl_mod.parse(p.edl or "{}")
        except edl_mod.EdlError as ex:
            raise HTTPException(400, f"时间轴数据有误：{ex}") from ex
        try:
            g = render_graph.build(e)
        except render_graph.GraphError as ex:
            raise HTTPException(400, str(ex)) from ex
        if not g.segments:
            raise HTTPException(400, "时间轴上没有任何画面内容")
        versions = service.asset_versions(s, g.asset_ids())
        stills = service.still_asset_ids(s, g.asset_ids())
    try:
        pl = render_plan.build_plan(g, asset_versions=versions, still_assets=stills)
    except render_plan.PlanError as ex:
        raise HTTPException(400, str(ex)) from ex
    try:
        render_plan.assert_no_secrets(pl)
    except render_plan.PlanSecurityError as ex:
        raise HTTPException(500, f"命令计划安全校验未通过：{ex}") from ex
    return ok({"plan": pl.to_dict(), "rev": p.rev,
               "hint": "本机渲染不计费；素材请按 assetId 解析为本地文件路径"})


# ---------------------------------------------------------------- 渲染

@router.get("/projects/{project_id}/render-quote")
def render_quote(project_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        p = _own(s, project_id, user)
        try:
            e = edl_mod.parse(p.edl or "{}")
        except edl_mod.EdlError as ex:
            raise HTTPException(400, f"时间轴数据有误：{ex}") from ex
        q = service.quote(e.computed_duration())
        q["duration"] = e.computed_duration()
        q["concurrency_limit"] = service.concurrency_limit(s, user)
        q["running"] = service.running_count(s, user.id)
        return ok(q)


class RenderIn(BaseModel):
    target: Optional[dict] = None


@router.post("/projects/{project_id}/render")
async def submit_render(project_id: int, body: RenderIn,
                        user: User = Depends(get_current_user)):
    """提交云渲染：询价 → 预扣 → 后台执行。余额不足/超并发直接拒绝，不建任务。

    必须是 async 端点：同步端点被 FastAPI 丢到线程池执行，那里没有事件循环，
    `asyncio.create_task` 会直接 RuntimeError。
    """
    with get_session() as s:
        p = _own(s, project_id, user)
        try:
            job = service.submit(s, user, p, target=body.target)
        except RenderError as e:
            raise HTTPException(400, str(e)) from e
        out = _job_out(job)
    service.start_background(out["id"])
    return ok({"job": out}, "已开始渲染，进度可在作品库查看")


class ReportIn(BaseModel):
    """桌面本机渲染完成后的回报（不计费，只为作品库与统计三端统一）。"""
    duration: float = 0.0
    output_size: int = 0
    output_url: str = ""
    status: str = RenderStatus.DONE
    error: str = ""


@router.post("/projects/{project_id}/render-report")
def report_local_render(project_id: int, body: ReportIn,
                        user: User = Depends(get_current_user)):
    with get_session() as s:
        p = _own(s, project_id, user)
        done = body.status != RenderStatus.FAILED
        job = EditRenderJob(
            project_id=p.id, user_id=user.id, edl_snapshot=p.edl,
            where=RenderWhere.LOCAL,
            status=RenderStatus.DONE if done else RenderStatus.FAILED,
            progress=1.0 if done else 0.0, stage="完成" if done else "失败",
            duration=max(0.0, float(body.duration or 0)),
            output_size=max(0, int(body.output_size or 0)),
            output_url=(body.output_url or "")[:2048],
            error=(body.error or "")[:2000],
            cost=0.0, billed=True, finished_at=datetime.utcnow())
        s.add(job)
        if done:
            p.status = ProjectStatus.DONE
            s.add(p)
        s.commit()
        s.refresh(job)
        # 本机渲染的 output_url 是用户自己机器上的路径，不是平台公网产物，原样回显即可
        return ok({"job": _job_out(job, with_url=True)}, "已记入作品库")


@router.get("/renders")
def list_renders(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
                 user: User = Depends(get_current_user)):
    with get_session() as s:
        rows = s.exec(select(EditRenderJob)
                      .where(EditRenderJob.user_id == user.id)
                      .order_by(EditRenderJob.id.desc())
                      .offset(offset).limit(limit)).all()
        return ok({"renders": [_job_out(j) for j in rows]})


@router.get("/renders/{job_id}")
def get_render(job_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        j = s.get(EditRenderJob, job_id)
        if not j or j.user_id != user.id:
            raise HTTPException(404, "渲染任务不存在")
        return ok({"job": _job_out(j)})


@router.get("/renders/{job_id}/download")
def download_render(job_id: int, user: User = Depends(get_current_user)):
    """成片下载：**门禁在这里判**，不在渲染入口判 ——
    免费用户也能渲染和在线预览，只是不能保存文件（design §5）。"""
    with get_session() as s:
        j = s.get(EditRenderJob, job_id)
        if not j or j.user_id != user.id:
            raise HTTPException(404, "渲染任务不存在")
        if j.status != RenderStatus.DONE or not j.output_url:
            raise HTTPException(400, "该任务还没有成片")
        if user_level(s, user) != "svip":
            raise HTTPException(403, "保存成片需开通会员；未开通可在线预览")
        # 门禁内才发放公网直链（列表接口一律不给，见 _job_out）
        return ok({"url": j.output_url, "size": j.output_size})


# ---------------------------------------------------------------- 一键成片

class OneTapIn(BaseModel):
    """一键成片入参。

    **唯一必填的是「说什么」**：workshop 给 brief、imitate 给 sourceText、manual 给 script。
    其余（风格样板、时长、音色、自有素材）全是可选增强，不给就走默认。
    """
    mode: str = one_tap.MODE_WORKSHOP
    brief: str = ""
    sourceText: str = ""
    script: str = ""
    referenceTitle: str = ""
    templateId: int = 0
    industryName: str = ""
    duration: int = 15
    voiceId: str = ""
    assetIds: list[int] = []
    canvas: Optional[dict] = None


def _one_tap_params(body: "OneTapIn") -> "one_tap.OneTapParams":
    """入参映射。询价与提交必须用同一份，否则会出现「报的价和扣的钱不是一回事」。"""
    return one_tap.OneTapParams(
        mode=(body.mode or "").strip() or one_tap.MODE_WORKSHOP,
        brief=body.brief or "",
        source_text=body.sourceText or "",
        script_text=body.script or "",
        reference_title=body.referenceTitle or "",
        template_id=int(body.templateId or 0),
        industry_name=body.industryName or "",
        duration=int(body.duration or 15),
        voice_id=body.voiceId or "",
        asset_ids=[int(x) for x in (body.assetIds or []) if x],
        canvas=body.canvas,
    )


@router.post("/one-tap/quote")
def one_tap_quote(body: OneTapIn, user: User = Depends(get_current_user)):
    """出片前询价。前端**必须**先调它、弹确认框，用户点了才准调 /one-tap。

    单镜 2.5 元、30 秒片子可能 30 元，是全站最贵的一条链路，
    不能让用户扣完才知道花了多少。
    """
    p = _one_tap_params(body)
    est = one_tap.estimate(p)
    with get_session() as s:
        from app.core import wallet
        u = s.get(User, user.id)
        est["balance"] = wallet.total_balance(u)
        est["enough"] = est["balance"] >= est["total"]
        # 免费用户在这里就要看到「需开通会员」，而不是先看一眼价格、
        # 满心欢喜点了提交才被拒。needMember 为真时前端应把按钮换成开通引导。
        est["needMember"] = user_level(s, u) == "guest"
    return ok(est)


@router.post("/one-tap")
async def one_tap_produce(body: OneTapIn, user: User = Depends(get_current_user)):
    """一键成片：说什么 → 脚本 → 分镜 → 逐镜画面 → 配音 → 云渲染。

    必须是 async 端点：编排要 `asyncio.create_task`，同步端点被 FastAPI 丢到线程池，
    那里没有事件循环（与 submit_render 同一个坑，见该处注释）。

    这里**不预扣任何费用** —— 各阶段各扣各的，单镜失败只退那一镜。
    返回的是编排任务 id，前端据此轮询进度；编排末尾会另起一条渲染任务。
    """
    p = _one_tap_params(body)
    with get_session() as s:
        try:
            job = one_tap.start(s, user, p)
        except one_tap.OneTapError as e:
            raise HTTPException(400, str(e)) from e
        job_id, user_id = job.id, user.id
        out = _job_out(job)

    try:
        one_tap.start_background(job_id, user_id, p)
    except one_tap.OneTapError as e:
        raise HTTPException(500, str(e)) from e
    return ok({"job": out}, "已开始生成，进度可在作品库查看")
