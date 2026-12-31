"""广告成片工坊 · 运营接口，路由前缀 `/api/ads/admin`（require_admin）。

运营粘贴口播文案建立样板，平台买单进行 DNA 预解析。
解析失败保留 failed 状态和原因，可通过 reparse 重试。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import select

from app.core.auth import require_admin
from app.core.db import User, get_session
from app.tools.ad_studio import prompts
from app.tools.ad_studio.models import AdIndustry, AdStyleTemplate, TemplateStatus
from app.tools.ad_studio.services import style_dna
from app.tools.ad_studio.services.ai_client import AiError

log = logging.getLogger("ad_studio.admin")
router = APIRouter(prefix="/api/ads/admin", tags=["ad-studio-admin"])

MAX_TEXT = 8000


# ---------------------------------------------------------------- 行业管理

@router.get("/industries")
def admin_industries(admin: User = Depends(require_admin)):
    with get_session() as s:
        rows = s.exec(select(AdIndustry).order_by(AdIndustry.sort)).all()
        return {"industries": [{"id": i.id, "code": i.code, "name": i.name,
                                "sort": i.sort, "enabled": i.enabled} for i in rows]}


class IndustryIn(BaseModel):
    code: str
    name: str
    sort: int = 100
    enabled: bool = True


@router.post("/industries")
def admin_industry_create(body: IndustryIn, admin: User = Depends(require_admin)):
    code = (body.code or "").strip()[:64]
    name = (body.name or "").strip()[:64]
    if not code or not name:
        raise HTTPException(400, "code 与 name 必填")
    with get_session() as s:
        if s.exec(select(AdIndustry).where(AdIndustry.code == code)).first():
            raise HTTPException(400, f"行业 code 已存在：{code}")
        i = AdIndustry(code=code, name=name, sort=body.sort, enabled=body.enabled)
        s.add(i)
        s.commit()
        s.refresh(i)
        return {"id": i.id}


class IndustryUpdateIn(BaseModel):
    name: Optional[str] = None
    sort: Optional[int] = None
    enabled: Optional[bool] = None


@router.put("/industries/{iid}")
def admin_industry_update(iid: int, body: IndustryUpdateIn,
                          admin: User = Depends(require_admin)):
    with get_session() as s:
        i = s.get(AdIndustry, iid)
        if not i:
            raise HTTPException(404, "行业不存在")
        if body.name is not None:
            i.name = body.name.strip()[:64] or i.name
        if body.sort is not None:
            i.sort = body.sort
        if body.enabled is not None:
            i.enabled = body.enabled
        s.add(i)
        s.commit()
        return {"ok": True}


# ---------------------------------------------------------------- 样板管理

def _admin_template_out(t: AdStyleTemplate, industry_name: str = "") -> dict:
    return {
        "id": t.id, "style_name": t.style_name, "industry_id": t.industry_id,
        "industry_name": industry_name, "status": t.status,
        "source_url": t.source_url, "source_title": t.source_title,
        "source_platform": t.source_platform,
        "hotspot_content_id": t.hotspot_content_id,
        "preview_cover": t.preview_cover, "duration_seconds": t.duration_seconds,
        "style_dna": t.style_dna or {}, "script_skeleton": t.script_skeleton or {},
        "transcript": (t.transcript or "")[:2000],
        "prompt_version": t.prompt_version, "error_message": t.error_message,
        "sort": t.sort, "created_at": str(t.created_at), "updated_at": str(t.updated_at),
    }


@router.get("/templates")
def admin_templates(status: str = "", industry_id: int = 0,
                    admin: User = Depends(require_admin)):
    with get_session() as s:
        q = select(AdStyleTemplate)
        if status:
            q = q.where(AdStyleTemplate.status == status)
        if industry_id:
            q = q.where(AdStyleTemplate.industry_id == industry_id)
        rows = s.exec(q.order_by(AdStyleTemplate.id.desc()).limit(300)).all()
        names = {i.id: i.name for i in s.exec(select(AdIndustry)).all()}
        return {"templates": [_admin_template_out(t, names.get(t.industry_id, ""))
                              for t in rows]}


def _parse_into(t: AdStyleTemplate) -> None:
    """平台买单跑 DNA 预解析，结果写回 t（不 commit，由调用方管理事务）。"""
    try:
        dna, skeleton, _tokens = style_dna.infer_dna_platform(
            t.transcript or "", title=t.source_title, duration=t.duration_seconds)
        t.style_dna = dna
        t.script_skeleton = skeleton
        t.prompt_version = prompts.PROMPT_VERSION
        t.status = TemplateStatus.DRAFT
        t.error_message = ""
    except AiError as e:
        t.status = TemplateStatus.FAILED
        t.error_message = str(e)[:2000]
    t.updated_at = datetime.utcnow()


class TemplateCreateIn(BaseModel):
    industry_id: int
    style_name: str = ""
    transcript: str               # 口播文案（运营用现有「提取文案」工具拿到后粘贴）
    source_url: str = ""
    source_title: str = ""
    source_platform: str = ""
    preview_cover: str = ""
    duration_seconds: Optional[int] = None


@router.post("/templates")
def admin_template_create(body: TemplateCreateIn, admin: User = Depends(require_admin)):
    """粘贴文案建样板 + 立即预解析（同步，单条秒级）。"""
    text = (body.transcript or "").strip()[:MAX_TEXT]
    if len(text) < 20:
        raise HTTPException(400, "请粘贴来源视频的口播文案（至少 20 字）")
    with get_session() as s:
        if not s.get(AdIndustry, body.industry_id):
            raise HTTPException(404, "行业不存在")
        t = AdStyleTemplate(
            industry_id=body.industry_id,
            style_name=(body.style_name or "").strip()[:128],
            transcript=text, source_url=(body.source_url or "").strip()[:2048],
            source_title=(body.source_title or "").strip()[:512],
            source_platform=(body.source_platform or "").strip()[:32],
            preview_cover=(body.preview_cover or "").strip()[:2048],
            duration_seconds=body.duration_seconds,
            status=TemplateStatus.PARSING, created_by=admin.id)
        _parse_into(t)
        if not t.style_name and isinstance(t.script_skeleton, dict):
            t.style_name = (t.source_title or "未命名样板")[:128]
        s.add(t)
        s.commit()
        s.refresh(t)
        return {"template": _admin_template_out(t)}


class TemplateUpdateIn(BaseModel):
    style_name: Optional[str] = None
    industry_id: Optional[int] = None
    style_dna: Optional[dict] = None       # 运营手工校正 DNA 字段
    preview_cover: Optional[str] = None
    sort: Optional[int] = None
    status: Optional[str] = None           # draft | published | offline


@router.put("/templates/{tid}")
def admin_template_update(tid: int, body: TemplateUpdateIn,
                          admin: User = Depends(require_admin)):
    with get_session() as s:
        t = s.get(AdStyleTemplate, tid)
        if not t:
            raise HTTPException(404, "样板不存在")
        if body.style_name is not None:
            t.style_name = body.style_name.strip()[:128] or t.style_name
        if body.industry_id is not None:
            if not s.get(AdIndustry, body.industry_id):
                raise HTTPException(404, "行业不存在")
            t.industry_id = body.industry_id
        # 只有传了**非空** DNA 才当作「运营手工校正」。传空对象一律忽略 ——
        # 解析失败的样板 style_dna 是 {}，编辑弹窗原样回传时会被 normalize 填满默认值，
        # 凭空造出一套与来源视频无关的风格，还会解禁上架按钮。
        if body.style_dna:
            dna, _skeleton = style_dna.normalize_dna(body.style_dna)
            t.style_dna = dna
        if body.preview_cover is not None:
            t.preview_cover = body.preview_cover.strip()[:2048]
        if body.sort is not None:
            t.sort = body.sort
        if body.status is not None:
            if body.status not in (TemplateStatus.DRAFT, TemplateStatus.PUBLISHED,
                                   TemplateStatus.OFFLINE):
                raise HTTPException(400, "status 仅支持 draft/published/offline")
            if body.status == TemplateStatus.PUBLISHED and not t.style_dna:
                raise HTTPException(400, "该样板尚未完成风格解析，不能上架")
            t.status = body.status
        t.updated_at = datetime.utcnow()
        s.add(t)
        s.commit()
        s.refresh(t)
        return {"template": _admin_template_out(t)}


@router.post("/seed-pack")
def admin_import_seed_pack(admin: User = Depends(require_admin)):
    """一键导入「抖音精选样板包」（docs/抖音广告业态分析与样板库规划.md）。

    幂等：按 style_name 去重、缺失行业自动补建启用；DNA 预置，零 AI 调用零成本。
    """
    from app.tools.ad_studio.seed_pack import import_pack
    with get_session() as s:
        result = import_pack(s, created_by=admin.id)
        return result


@router.post("/templates/{tid}/reparse")
def admin_template_reparse(tid: int, admin: User = Depends(require_admin)):
    """按当前 prompt 版本重跑 DNA（样板升级/解析失败重试）。已引用该样板的用户工程
    存的是 dna_snapshot，不受影响（spec: video-style-dna）。"""
    with get_session() as s:
        t = s.get(AdStyleTemplate, tid)
        if not t:
            raise HTTPException(404, "样板不存在")
        if len((t.transcript or "").strip()) < 20:
            raise HTTPException(400, "该样板没有口播文案，无法解析")
        was_published = t.status == TemplateStatus.PUBLISHED
        _parse_into(t)
        if was_published and t.status == TemplateStatus.DRAFT:
            t.status = TemplateStatus.PUBLISHED   # 上架样板重解析成功后保持上架
        s.add(t)
        s.commit()
        s.refresh(t)
        return {"template": _admin_template_out(t)}
