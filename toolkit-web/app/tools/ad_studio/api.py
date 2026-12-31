"""广告成片工坊 · 用户接口，路由前缀 `/api/ads`。

门禁（PDF 第七节）：免费用户可浏览样板库（预览引流）；风格解析 / 脚本生成 / 仿写 /
分镜 / 工程保存均需会员（has_all_vip）。AI 调用成本走 ai_proxy 钱包实时计费。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from app.core.auth import get_current_user
from app.core.billing import has_all_vip
from app.core.db import User, get_session
from app.tools.ad_studio.models import (AdIndustry, AdProject, AdStyleTemplate,
                                        ProjectStatus, TemplateStatus)
from app.tools.ad_studio.services import script_gen, storyboard, style_dna
from app.tools.ad_studio.services.ai_client import AiError

log = logging.getLogger("ad_studio.api")
router = APIRouter(prefix="/api/ads", tags=["ad-studio"])

MAX_TEXT = 8000


def _require_member(session, user: User) -> None:
    if getattr(user, "is_admin", False):
        return
    if not has_all_vip(session, user.id):
        raise HTTPException(403, "该功能需开通会员后使用")


def _template_out(t: AdStyleTemplate, industry_name: str = "", with_detail: bool = False) -> dict:
    out = {
        "id": t.id, "style_name": t.style_name, "industry_id": t.industry_id,
        "industry_name": industry_name, "preview_cover": t.preview_cover,
        "source_platform": t.source_platform, "duration_seconds": t.duration_seconds,
        # 示例片：平台用该样板生成的原创演示片（不是采集来的原片）。
        # 光给「风格名 + 标签」用户没法判断要不要模仿，得能直接看片。
        "demo_video_url": t.demo_video_url, "demo_status": t.demo_status,
        "dna_brief": {k: (t.style_dna or {}).get(k) for k in
                      ("rhythm", "narrative_model", "bgm_emotion", "tone")},
    }
    if with_detail:
        out.update({"style_dna": t.style_dna or {}, "script_skeleton": t.script_skeleton or {}})
    return out


def _project_out(p: AdProject, with_detail: bool = False) -> dict:
    out = {
        "id": p.id, "project_name": p.project_name, "mode": p.mode,
        "template_id": p.template_id, "status": p.status,
        "duration_seconds": p.duration_seconds, "cost": round(p.cost or 0, 4),
        "has_audio": bool(p.audio_url), "has_video": bool(p.video_url),
        "error_message": p.error_message,
        "created_at": str(p.created_at), "updated_at": str(p.updated_at),
    }
    if with_detail:
        out.update({"source_text": p.source_text or "", "script_json": p.script_json or {},
                    "storyboard_json": p.storyboard_json or [],
                    "subtitle_json": p.subtitle_json or [],
                    "dna_snapshot": p.dna_snapshot or {},
                    "audio_url": p.audio_url, "video_url": p.video_url,
                    "project_data": p.project_data or {}})
    return out


def _load_dna(session, template_id: Optional[int], dna_json: Optional[dict]) -> tuple[Optional[dict], Optional[AdStyleTemplate]]:
    """DNA 来源二选一：样板库（须已上架）或调用方带入的 DNA（自选视频 B 解析结果）。"""
    if template_id:
        t = session.get(AdStyleTemplate, template_id)
        if not t or t.status != TemplateStatus.PUBLISHED:
            raise HTTPException(404, "样板不存在或未上架")
        return (t.style_dna or {}), t
    if dna_json and isinstance(dna_json, dict):
        return dna_json, None
    return None, None


# ---------------------------------------------------------------- 样板库浏览（免费可看）

@router.get("/industries")
def list_industries(user: User = Depends(get_current_user)):
    with get_session() as s:
        rows = s.exec(select(AdIndustry).where(AdIndustry.enabled == True)  # noqa: E712
                      .order_by(AdIndustry.sort)).all()
        return {"industries": [{"id": i.id, "code": i.code, "name": i.name} for i in rows]}


@router.get("/templates")
def list_templates(industry_id: int = 0, user: User = Depends(get_current_user)):
    with get_session() as s:
        q = select(AdStyleTemplate).where(AdStyleTemplate.status == TemplateStatus.PUBLISHED)
        if industry_id:
            q = q.where(AdStyleTemplate.industry_id == industry_id)
        rows = s.exec(q.order_by(AdStyleTemplate.sort, AdStyleTemplate.id.desc()).limit(200)).all()
        names = {i.id: i.name for i in s.exec(select(AdIndustry)).all()}
        return {"templates": [_template_out(t, names.get(t.industry_id, "")) for t in rows]}


@router.get("/templates/{template_id}")
def template_detail(template_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        t = s.get(AdStyleTemplate, template_id)
        if not t or t.status != TemplateStatus.PUBLISHED:
            raise HTTPException(404, "样板不存在或未上架")
        ind = s.get(AdIndustry, t.industry_id) if t.industry_id else None
        detail = _template_out(t, ind.name if ind else "", with_detail=True)
        # 该样板下已公开的用户作品：既是更真实的示例，也让作品作者获得曝光
        try:
            from app.tools.showcase.api import template_examples
            detail["examples"] = template_examples(s, t.id)
        except Exception:  # noqa: BLE001  广场不可用不该让样板详情打不开
            detail["examples"] = []
        return {"template": detail}


# ---------------------------------------------------------------- 风格解析（会员）

class StyleParseIn(BaseModel):
    text: str = ""            # B 视频口播文案（前端先用现有「提取文案」老功能拿到）
    title: str = ""
    duration: Optional[int] = None


@router.post("/style/parse")
def parse_style(body: StyleParseIn, user: User = Depends(get_current_user)):
    """自选视频 B 风格解析（v1 文本通道：文案→DNA；用户钱包计费）。"""
    text = (body.text or "").strip()[:MAX_TEXT]
    if len(text) < 20:
        raise HTTPException(400, "请先提取/粘贴 B 视频的口播文案（至少 20 字）")
    with get_session() as s:
        _require_member(s, user)
        try:
            dna, skeleton, cost = style_dna.infer_dna_user(
                s, user, text, title=body.title.strip(), duration=body.duration)
        except AiError as e:
            raise HTTPException(502, f"风格解析失败：{e}")
        return {"style_dna": dna, "script_skeleton": skeleton, "cost": cost}


# ---------------------------------------------------------------- 脚本生成（会员）

class AdScriptIn(BaseModel):
    product_desc: str
    industry_id: Optional[int] = None
    template_id: Optional[int] = None
    duration: int = 30        # 15 | 30


@router.post("/script/ad")
def ad_script(body: AdScriptIn, user: User = Depends(get_current_user)):
    desc = (body.product_desc or "").strip()[:2000]
    if len(desc) < 4:
        raise HTTPException(400, "请描述你的产品/店铺（如：手工棉被，主打加厚保暖）")
    with get_session() as s:
        _require_member(s, user)
        dna, tpl = _load_dna(s, body.template_id, None)
        industry_name = ""
        iid = body.industry_id or (tpl.industry_id if tpl else None)
        if iid:
            ind = s.get(AdIndustry, iid)
            industry_name = ind.name if ind else ""
        try:
            script, cost = script_gen.gen_ad_script(s, user, desc, industry_name,
                                                    dna, duration_s=body.duration)
        except AiError as e:
            raise HTTPException(502, f"脚本生成失败：{e}")
        return {"script": script, "cost": cost, "dna": dna or {}}


class ImitateIn(BaseModel):
    source_text: str          # A 视频口播文案
    template_id: Optional[int] = None
    style_dna: Optional[dict] = None   # 自选视频 B 的解析结果


@router.post("/script/imitate")
def imitate_script(body: ImitateIn, user: User = Depends(get_current_user)):
    text = (body.source_text or "").strip()[:MAX_TEXT]
    if len(text) < 20:
        raise HTTPException(400, "请先提取/粘贴 A 视频的口播文案（至少 20 字）")
    with get_session() as s:
        _require_member(s, user)
        dna, _tpl = _load_dna(s, body.template_id, body.style_dna)
        if dna is None:
            raise HTTPException(400, "请选择样板风格，或先解析自选视频 B 的风格")
        try:
            out, cost = script_gen.adapt_copy(s, user, text, dna)
        except AiError as e:
            raise HTTPException(502, f"仿写失败：{e}")
        return {"result": out, "cost": cost, "dna": dna}


class StoryboardIn(BaseModel):
    voiceover: str            # 已确认的口播全文（脚本 segments 拼接或仿写 voiceover）
    template_id: Optional[int] = None
    style_dna: Optional[dict] = None
    # 用户所选成片时长，用于收口分镜总时长。
    # 用 float 收 —— 仿写模式传的是模型估算的 est_seconds（常见 28.5 这种小数），
    # 声明成 int 会被 pydantic 直接判 422，整个分镜功能在仿写路径上不可用。
    target_seconds: Optional[float] = None


@router.post("/storyboard")
def make_storyboard(body: StoryboardIn, user: User = Depends(get_current_user)):
    text = (body.voiceover or "").strip()[:MAX_TEXT]
    if len(text) < 10:
        raise HTTPException(400, "口播脚本为空")
    with get_session() as s:
        _require_member(s, user)
        dna, _tpl = _load_dna(s, body.template_id, body.style_dna)
        target = round(body.target_seconds) if body.target_seconds else None
        try:
            shots, cost = storyboard.gen_storyboard(s, user, text, dna,
                                                    target_seconds=target)
        except AiError as e:
            raise HTTPException(502, f"分镜生成失败：{e}")
        return {"storyboard": shots, "cost": cost}


# ---------------------------------------------------------------- 我的工程作品库（会员）

class ProjectIn(BaseModel):
    project_name: str = ""
    mode: str = "ad_workshop"          # ad_workshop | imitate
    industry_id: Optional[int] = None
    template_id: Optional[int] = None
    dna_snapshot: Optional[dict] = None
    source_text: str = ""
    script_json: Optional[dict] = None
    storyboard_json: Optional[list] = None
    duration_seconds: Optional[int] = None
    cost: float = 0.0                  # 前序生成步骤累计花费（前端透传，仅展示用）


@router.post("/projects")
def create_project(body: ProjectIn, user: User = Depends(get_current_user)):
    with get_session() as s:
        _require_member(s, user)
        name = (body.project_name or "").strip() or \
            f"广告工程 {datetime.now().strftime('%m-%d %H:%M')}"
        p = AdProject(user_id=user.id, project_name=name[:255],
                      mode=body.mode if body.mode in ("ad_workshop", "imitate") else "ad_workshop",
                      industry_id=body.industry_id, template_id=body.template_id,
                      dna_snapshot=body.dna_snapshot, source_text=(body.source_text or "")[:MAX_TEXT],
                      script_json=body.script_json, storyboard_json=body.storyboard_json,
                      duration_seconds=body.duration_seconds,
                      status=ProjectStatus.DRAFT, cost=max(0.0, float(body.cost or 0)))
        s.add(p)
        s.commit()
        s.refresh(p)
        return {"project": _project_out(p)}


@router.get("/projects")
def list_projects(user: User = Depends(get_current_user)):
    with get_session() as s:
        rows = s.exec(select(AdProject).where(AdProject.user_id == user.id)
                      .order_by(AdProject.updated_at.desc()).limit(100)).all()
        return {"projects": [_project_out(p) for p in rows]}


@router.get("/projects/{project_id}")
def project_detail(project_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        p = s.get(AdProject, project_id)
        if not p or p.user_id != user.id:
            raise HTTPException(404, "工程不存在")
        return {"project": _project_out(p, with_detail=True)}


class ProjectUpdateIn(BaseModel):
    project_name: Optional[str] = None
    source_text: Optional[str] = None
    script_json: Optional[dict] = None
    storyboard_json: Optional[list] = None
    subtitle_json: Optional[list] = None
    project_data: Optional[dict] = None
    duration_seconds: Optional[int] = None
    audio_url: Optional[str] = None    # TTS 产物（前端走 /api/proxy/tts 后回填）
    add_cost: Optional[float] = None   # 本次外部生成动作的花费，累加到工程 cost（仅展示用）


@router.put("/projects/{project_id}")
def update_project(project_id: int, body: ProjectUpdateIn,
                   user: User = Depends(get_current_user)):
    with get_session() as s:
        p = s.get(AdProject, project_id)
        if not p or p.user_id != user.id:
            raise HTTPException(404, "工程不存在")
        if body.project_name is not None:
            p.project_name = body.project_name.strip()[:255] or p.project_name
        if body.source_text is not None:
            p.source_text = body.source_text[:MAX_TEXT]
        for field in ("script_json", "storyboard_json", "subtitle_json",
                      "project_data", "duration_seconds"):
            v = getattr(body, field)
            if v is not None:
                setattr(p, field, v)
        if body.audio_url is not None:
            p.audio_url = body.audio_url.strip()[:2048]
        if body.add_cost:
            p.cost = round((p.cost or 0) + max(0.0, float(body.add_cost)), 4)
        p.updated_at = datetime.utcnow()
        s.add(p)
        s.commit()
        s.refresh(p)
        return {"project": _project_out(p, with_detail=True)}


@router.delete("/projects/{project_id}")
def delete_project(project_id: int, user: User = Depends(get_current_user)):
    with get_session() as s:
        p = s.get(AdProject, project_id)
        if not p or p.user_id != user.id:
            raise HTTPException(404, "工程不存在")
        s.delete(p)
        s.commit()
        return {"ok": True}
