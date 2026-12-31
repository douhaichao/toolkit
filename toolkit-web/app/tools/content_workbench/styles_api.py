"""风格库路由（M2）：admin 侧（分类/博主/样本/蒸馏/卡片管理）+ 用户侧风格列表。

匿名化硬约束（合规一票否决线）：用户侧唯一端点 GET /api/wb/styles 只查 WbStyleCard/WbCategory，
物理上不查询 WbBlogger；skill_prompt / style_card_json / 博主信息只出现在 admin 路由与服务端内部。
"""
from __future__ import annotations

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import select

from app.core import settings_store as store
from app.core.auth import get_current_user, require_admin
from app.core.config import settings
from app.core.db import (User, WbBlogger, WbCategory, WbItem, WbStyleCard, WbStyleSample,
                         WbTemplate, get_session)
from app.tools.content_workbench import distill, prompts

router = APIRouter(prefix="/api/wb", tags=["content-workbench-styles"])

PLATFORMS = ("douyin", "xhs")


def _cat_name_map(s) -> dict[int, str]:
    return {c.id: c.name for c in s.exec(select(WbCategory)).all()}


# ============================ 用户侧（匿名） ============================

@router.get("/styles")
def wb_styles(user: User = Depends(get_current_user)):
    """已上架风格卡（匿名）：仅 id/风格名/平台/分类名——不查博主表、不下发卡片内容。"""
    with get_session() as s:
        cats = _cat_name_map(s)
        rows = s.exec(select(WbStyleCard).where(WbStyleCard.status == "published")
                      .order_by(WbStyleCard.platform, WbStyleCard.sort, WbStyleCard.id)).all()
        return {"styles": [{"id": c.id, "name": c.name, "platform": c.platform,
                            "category_name": cats.get(c.category_id, "")} for c in rows]}


# ============================ admin · 分类 ============================

@router.get("/admin/categories")
def admin_categories(admin: User = Depends(require_admin)):
    with get_session() as s:
        rows = s.exec(select(WbCategory).order_by(WbCategory.platform, WbCategory.sort)).all()
        return {"categories": [{"id": c.id, "platform": c.platform, "name": c.name,
                                "sort": c.sort, "status": c.status} for c in rows]}


class CategoryIn(BaseModel):
    platform: str
    name: str
    sort: int = 0


@router.post("/admin/categories")
def admin_category_create(body: CategoryIn, admin: User = Depends(require_admin)):
    if body.platform not in PLATFORMS:
        raise HTTPException(400, "platform 仅支持 douyin / xhs")
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "分类名不能为空")
    with get_session() as s:
        if s.exec(select(WbCategory).where(WbCategory.platform == body.platform,
                                           WbCategory.name == name)).first():
            raise HTTPException(400, "该平台下已有同名分类")
        c = WbCategory(platform=body.platform, name=name, sort=body.sort)
        s.add(c); s.commit(); s.refresh(c)
        return {"id": c.id}


class CategoryUpdateIn(BaseModel):
    name: str | None = None
    sort: int | None = None
    status: str | None = None


@router.put("/admin/categories/{cid}")
def admin_category_update(cid: int, body: CategoryUpdateIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        c = s.get(WbCategory, cid)
        if not c:
            raise HTTPException(404, "分类不存在")
        if body.name is not None and body.name.strip():
            dup = s.exec(select(WbCategory).where(WbCategory.platform == c.platform,
                                                  WbCategory.name == body.name.strip(),
                                                  WbCategory.id != cid)).first()
            if dup:
                raise HTTPException(400, "该平台下已有同名分类")
            c.name = body.name.strip()
        if body.sort is not None:
            c.sort = body.sort
        if body.status in ("on", "off"):
            c.status = body.status
        s.add(c); s.commit()
        return {"ok": True}


# ============================ admin · 博主与样本 ============================

@router.get("/admin/bloggers")
def admin_bloggers(platform: str = "", category_id: int = 0, admin: User = Depends(require_admin)):
    with get_session() as s:
        cond = []
        if platform in PLATFORMS:
            cond.append(WbBlogger.platform == platform)
        if category_id:
            cond.append(WbBlogger.category_id == category_id)
        rows = s.exec(select(WbBlogger).where(*cond).order_by(WbBlogger.id.desc())).all() if cond \
            else s.exec(select(WbBlogger).order_by(WbBlogger.id.desc())).all()
        cats = _cat_name_map(s)
        out = []
        for b in rows:
            n = s.exec(select(func.count(WbStyleSample.id))
                       .where(WbStyleSample.blogger_id == b.id)).one()
            card = s.exec(select(WbStyleCard).where(WbStyleCard.blogger_id == b.id)).first()
            out.append({"id": b.id, "category_id": b.category_id,
                        "category_name": cats.get(b.category_id, ""), "platform": b.platform,
                        "name": b.name, "home_url": b.home_url, "note": b.note, "status": b.status,
                        "sample_count": int(n if not isinstance(n, tuple) else n[0]),
                        "card_id": card.id if card else None,
                        "card_status": card.status if card else None})
        return {"bloggers": out}


class BloggerIn(BaseModel):
    category_id: int
    name: str
    home_url: str = ""
    note: str = ""


@router.post("/admin/bloggers")
def admin_blogger_create(body: BloggerIn, admin: User = Depends(require_admin)):
    if not (body.name or "").strip():
        raise HTTPException(400, "博主名称不能为空")
    with get_session() as s:
        cat = s.get(WbCategory, body.category_id)
        if not cat:
            raise HTTPException(400, "分类不存在")
        b = WbBlogger(category_id=cat.id, platform=cat.platform, name=body.name.strip(),
                      home_url=(body.home_url or "")[:1024], note=body.note or "")
        s.add(b); s.commit(); s.refresh(b)
        return {"id": b.id}


class BloggerUpdateIn(BaseModel):
    category_id: int | None = None
    name: str | None = None
    home_url: str | None = None
    note: str | None = None
    status: str | None = None


@router.put("/admin/bloggers/{bid}")
def admin_blogger_update(bid: int, body: BloggerUpdateIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        b = s.get(WbBlogger, bid)
        if not b:
            raise HTTPException(404, "博主不存在")
        if body.category_id is not None:
            cat = s.get(WbCategory, body.category_id)
            if not cat:
                raise HTTPException(400, "分类不存在")
            b.category_id = cat.id
            b.platform = cat.platform
        if body.name is not None and body.name.strip():
            b.name = body.name.strip()
        if body.home_url is not None:
            b.home_url = body.home_url[:1024]
        if body.note is not None:
            b.note = body.note
        if body.status in ("active", "off"):
            b.status = body.status
        s.add(b); s.commit()
        return {"ok": True}


@router.get("/admin/bloggers/{bid}/samples")
def admin_samples(bid: int, admin: User = Depends(require_admin)):
    with get_session() as s:
        rows = s.exec(select(WbStyleSample).where(WbStyleSample.blogger_id == bid)
                      .order_by(WbStyleSample.id.desc())).all()
        return {"samples": [{"id": x.id, "title": x.title, "content": x.content,
                             "source": x.source, "created_at": str(x.created_at)} for x in rows]}


class SampleIn(BaseModel):
    title: str = ""
    content: str = ""
    item_id: int | None = None   # 传 item_id 则从（操作者自己的）内容池条目带入快照


@router.post("/admin/bloggers/{bid}/samples")
def admin_sample_create(bid: int, body: SampleIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        if not s.get(WbBlogger, bid):
            raise HTTPException(404, "博主不存在")
        if body.item_id:
            it = s.get(WbItem, int(body.item_id))
            if not it or it.user_id != admin.id:
                raise HTTPException(404, "内容池条目不存在（只能带入自己内容池的素材）")
            if not (it.content_text or "").strip():
                raise HTTPException(400, "该条目没有文案正文，请先提取文案")
            sm = WbStyleSample(blogger_id=bid, title=it.title[:512],
                               content=it.content_text, source="item")
        else:
            content = (body.content or "").strip()
            if not content:
                raise HTTPException(400, "样本正文不能为空")
            sm = WbStyleSample(blogger_id=bid, title=(body.title or "").strip()[:512],
                               content=content[:20000], source="manual")
        s.add(sm); s.commit(); s.refresh(sm)
        return {"id": sm.id}


@router.delete("/admin/samples/{sid}")
def admin_sample_delete(sid: int, admin: User = Depends(require_admin)):
    with get_session() as s:
        sm = s.get(WbStyleSample, sid)
        if not sm:
            raise HTTPException(404, "样本不存在")
        s.delete(sm); s.commit()
        return {"ok": True}


# ============================ admin · 蒸馏与风格卡 ============================

MIN_SAMPLES = 3
WARN_SAMPLES = 10


def _pick_model(model: str) -> str:
    return (model or "").strip() or store.get_str(
        "wb_default_chat_model", settings.wb_default_chat_model) or "qwen-plus"


class DistillIn(BaseModel):
    model: str = ""


@router.post("/admin/bloggers/{bid}/distill")
def admin_distill(bid: int, body: DistillIn, admin: User = Depends(require_admin)):
    """一键蒸馏：样本 → 风格卡（draft）。已上架卡 409（先下架）；重蒸馏覆盖草稿。"""
    from app.tools.ai_proxy.chat_service import chat_complete
    with get_session() as s:
        b = s.get(WbBlogger, bid)
        if not b:
            raise HTTPException(404, "博主不存在")
        existing = s.exec(select(WbStyleCard).where(WbStyleCard.blogger_id == bid)).first()
        if existing and existing.status == "published":
            raise HTTPException(409, "该博主的风格卡已上架，请先下架再重新蒸馏")
        samples = s.exec(select(WbStyleSample).where(WbStyleSample.blogger_id == bid)
                         .order_by(WbStyleSample.id)).all()
        if len(samples) < MIN_SAMPLES:
            raise HTTPException(400, f"样本不足（当前 {len(samples)} 条，至少 {MIN_SAMPLES} 条）")
        model = _pick_model(body.model)
        user_prompt = distill.build_distill_user(
            [{"title": x.title, "content": x.content} for x in samples[:30]])
        r = chat_complete(s, admin, model=model, system=distill.DISTILL_SYSTEM,
                          user_text=user_prompt, note=f"风格蒸馏 · {b.name}"[:200],
                          title="风格蒸馏")
        try:
            card = distill.parse_card(r["content"])
        except Exception as e:  # noqa: BLE001
            # 已按实际 tokens 结算（内容确已产出，只是结构不合规），提示重试
            raise HTTPException(502, f"蒸馏产出解析失败（{str(e)[:80]}），请重试") from e
        name = (card.get("suggest_name") or f"{b.platform} 风格 #{bid}").strip()[:64]
        skill = distill.render_skill(card)
        now = datetime.utcnow()
        if existing:
            existing.name = name
            existing.category_id = b.category_id
            existing.platform = b.platform
            existing.style_card_json = json.dumps(card, ensure_ascii=False)
            existing.skill_prompt = skill
            existing.status = "draft"
            existing.sample_count = len(samples)
            existing.model = model
            existing.cost = r["cost"]
            existing.updated_at = now
            s.add(existing); s.commit(); s.refresh(existing)
            cid = existing.id
        else:
            c = WbStyleCard(blogger_id=bid, category_id=b.category_id, platform=b.platform,
                            name=name, style_card_json=json.dumps(card, ensure_ascii=False),
                            skill_prompt=skill, status="draft", sample_count=len(samples),
                            model=model, cost=r["cost"])
            s.add(c); s.commit(); s.refresh(c)
            cid = c.id
        warn = f"样本仅 {len(samples)} 条（建议 ≥{WARN_SAMPLES}），风格还原度可能打折" \
            if len(samples) < WARN_SAMPLES else ""
        return {"card_id": cid, "name": name, "cost": r["cost"], "warn": warn}


def _card_out(c: WbStyleCard, s, with_detail: bool = False) -> dict:
    cats = _cat_name_map(s)
    b = s.get(WbBlogger, c.blogger_id)
    out = {"id": c.id, "name": c.name, "platform": c.platform,
           "category_id": c.category_id, "category_name": cats.get(c.category_id, ""),
           "blogger_id": c.blogger_id, "blogger_name": b.name if b else "",
           "status": c.status, "sort": c.sort, "sample_count": c.sample_count,
           "model": c.model, "cost": c.cost, "updated_at": str(c.updated_at)}
    if with_detail:
        try:
            out["style_card"] = json.loads(c.style_card_json or "{}")
        except Exception:  # noqa: BLE001
            out["style_card"] = {}
        out["skill_prompt"] = c.skill_prompt
    return out


@router.get("/admin/styles")
def admin_styles(status: str = "", admin: User = Depends(require_admin)):
    with get_session() as s:
        q = select(WbStyleCard).order_by(WbStyleCard.platform, WbStyleCard.sort, WbStyleCard.id.desc())
        if status in ("draft", "published", "off"):
            q = select(WbStyleCard).where(WbStyleCard.status == status) \
                .order_by(WbStyleCard.platform, WbStyleCard.sort, WbStyleCard.id.desc())
        rows = s.exec(q).all()
        return {"styles": [_card_out(c, s) for c in rows]}


@router.get("/admin/styles/{cid}")
def admin_style_detail(cid: int, admin: User = Depends(require_admin)):
    with get_session() as s:
        c = s.get(WbStyleCard, cid)
        if not c:
            raise HTTPException(404, "风格卡不存在")
        return {"style": _card_out(c, s, with_detail=True)}


class StyleUpdateIn(BaseModel):
    name: str | None = None
    style_card_json: str | None = None
    sort: int | None = None


@router.put("/admin/styles/{cid}")
def admin_style_update(cid: int, body: StyleUpdateIn, admin: User = Depends(require_admin)):
    """编辑风格名/卡片 JSON；卡片变更时由渲染模板重渲染 skill_prompt（单一来源）。"""
    with get_session() as s:
        c = s.get(WbStyleCard, cid)
        if not c:
            raise HTTPException(404, "风格卡不存在")
        if body.name is not None and body.name.strip():
            c.name = body.name.strip()[:64]
        if body.sort is not None:
            c.sort = body.sort
        if body.style_card_json is not None:
            try:
                card = json.loads(body.style_card_json)
                assert isinstance(card, dict)
            except Exception as e:  # noqa: BLE001
                raise HTTPException(400, "卡片不是合法 JSON 对象") from e
            c.style_card_json = json.dumps(card, ensure_ascii=False)
            c.skill_prompt = distill.render_skill(card)
        c.updated_at = datetime.utcnow()
        s.add(c); s.commit(); s.refresh(c)
        return {"ok": True, "skill_prompt": c.skill_prompt}


class TryoutIn(BaseModel):
    template_key: str
    topic: str
    model: str = ""


@router.post("/admin/styles/{cid}/tryout")
def admin_style_tryout(cid: int, body: TryoutIn, admin: User = Depends(require_admin)):
    """试跑质检：风格卡 + 体裁 + 主题 → 样稿（只返回不落创作记录；管理员钱包计费）。"""
    from app.tools.ai_proxy.chat_service import chat_complete
    topic = (body.topic or "").strip()
    if not topic:
        raise HTTPException(400, "请填写试跑主题")
    with get_session() as s:
        c = s.get(WbStyleCard, cid)
        if not c:
            raise HTTPException(404, "风格卡不存在")
        t = s.exec(select(WbTemplate).where(WbTemplate.key == (body.template_key or "").strip(),
                                            WbTemplate.status == "on")).first()
        if not t:
            raise HTTPException(400, "体裁模板不存在或已停用")
        system = prompts.SYSTEM_BASE + "\n\n" + c.skill_prompt
        user_prompt = "\n\n".join([
            t.template_text.strip(),
            f"创作方式：围绕以下主题，用上述指定风格创作。\n【主题】\n{topic}",
        ])
        model = _pick_model(body.model)
        r = chat_complete(s, admin, model=model, system=system, user_text=user_prompt,
                          note=f"风格试跑 · {c.name}"[:200], title="风格试跑")
        return {"content": prompts.parse_output(r["content"]), "cost": r["cost"]}


@router.post("/admin/styles/{cid}/publish")
def admin_style_publish(cid: int, admin: User = Depends(require_admin)):
    with get_session() as s:
        c = s.get(WbStyleCard, cid)
        if not c:
            raise HTTPException(404, "风格卡不存在")
        if not (c.skill_prompt or "").strip():
            raise HTTPException(400, "风格卡内容为空，请先蒸馏/编辑")
        c.status = "published"
        c.updated_at = datetime.utcnow()
        s.add(c); s.commit()
        return {"ok": True}


@router.post("/admin/styles/{cid}/unpublish")
def admin_style_unpublish(cid: int, admin: User = Depends(require_admin)):
    with get_session() as s:
        c = s.get(WbStyleCard, cid)
        if not c:
            raise HTTPException(404, "风格卡不存在")
        c.status = "off"
        c.updated_at = datetime.utcnow()
        s.add(c); s.commit()
        return {"ok": True}
