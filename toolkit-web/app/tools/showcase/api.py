"""作品广场接口，前缀 `/api/v1/showcase`。

用户侧：发布（需明确同意）→ 我的投稿 → 撤回；广场浏览 / 点赞。
运营侧：审核、加精、下架。

公开列表**不需要登录**也能看（广场就是要对外的），但点赞与发布要登录。
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import select

from app.core.auth import get_current_user, require_admin
from app.core.db import User, get_session
from app.tools.editor.models import EditRenderJob, RenderStatus
from app.tools.showcase.models import ShowcaseItem, ShowcaseLike, ShowcaseStatus

log = logging.getLogger("showcase")
router = APIRouter(prefix="/api/v1/showcase", tags=["showcase"])


def ok(data: Any = None, message: str = "success") -> dict:
    return {"code": 0, "message": message, "data": data if data is not None else {}}


def _item_out(it: ShowcaseItem, *, mine: bool = False) -> dict:
    out = {
        "id": it.id, "title": it.title or "未命名作品",
        "description": it.description,
        "video_url": it.video_url, "cover_url": it.cover_url,
        "duration": round(it.duration or 0, 1),
        "author": it.author_alias or "匿名创作者",
        "template_id": it.template_id, "industry_id": it.industry_id,
        "views": it.views, "likes": it.likes, "featured": it.featured,
        "created_at": str(it.created_at),
    }
    if mine:      # 只有本人/运营才看得到审核状态与驳回理由
        out.update({"status": it.status, "reject_reason": it.reject_reason,
                    "consented": it.consented, "render_job_id": it.render_job_id})
    return out


# ---------------------------------------------------------------- 广场（公开）

@router.get("/feed")
def feed(industry_id: int = 0, template_id: int = 0,
         sort: str = Query("latest", pattern="^(latest|hot|featured)$"),
         limit: int = Query(24, ge=1, le=60), offset: int = Query(0, ge=0)):
    """广场信息流。**不需要登录** —— 广场本来就是对外展示的。"""
    with get_session() as s:
        q = select(ShowcaseItem).where(ShowcaseItem.status == ShowcaseStatus.APPROVED,
                                       ShowcaseItem.consented == True)   # noqa: E712
        if industry_id:
            q = q.where(ShowcaseItem.industry_id == industry_id)
        if template_id:
            q = q.where(ShowcaseItem.template_id == template_id)
        if sort == "hot":
            q = q.order_by(ShowcaseItem.likes.desc(), ShowcaseItem.views.desc())
        elif sort == "featured":
            q = q.where(ShowcaseItem.featured == True)                   # noqa: E712
            q = q.order_by(ShowcaseItem.sort, ShowcaseItem.id.desc())
        else:
            q = q.order_by(ShowcaseItem.featured.desc(), ShowcaseItem.id.desc())
        rows = s.exec(q.offset(offset).limit(limit)).all()
        total = s.exec(select(func.count(ShowcaseItem.id)).where(
            ShowcaseItem.status == ShowcaseStatus.APPROVED,
            ShowcaseItem.consented == True)).one()                       # noqa: E712
        return ok({"items": [_item_out(i) for i in rows], "total": int(total),
                   "limit": limit, "offset": offset})


@router.get("/items/{item_id}")
def item_detail(item_id: int):
    with get_session() as s:
        it = s.get(ShowcaseItem, item_id)
        if not it or it.status != ShowcaseStatus.APPROVED or not it.consented:
            raise HTTPException(404, "作品不存在或已下架")
        it.views = (it.views or 0) + 1
        s.add(it)
        s.commit()
        s.refresh(it)
        return ok({"item": _item_out(it)})


@router.post("/items/{item_id}/like")
def like_item(item_id: int, user: User = Depends(get_current_user)):
    """点赞（同一用户只算一次，再点即取消）。"""
    with get_session() as s:
        it = s.get(ShowcaseItem, item_id)
        if not it or it.status != ShowcaseStatus.APPROVED:
            raise HTTPException(404, "作品不存在或已下架")
        existed = s.exec(select(ShowcaseLike).where(
            ShowcaseLike.item_id == item_id,
            ShowcaseLike.user_id == user.id)).first()
        if existed:
            s.delete(existed)
            it.likes = max(0, (it.likes or 0) - 1)
            liked = False
        else:
            s.add(ShowcaseLike(item_id=item_id, user_id=user.id))
            it.likes = (it.likes or 0) + 1
            liked = True
        s.add(it)
        s.commit()
        return ok({"liked": liked, "likes": it.likes})


# ---------------------------------------------------------------- 投稿（用户）

class PublishIn(BaseModel):
    render_job_id: int
    title: str = ""
    description: str = ""
    author_alias: str = ""
    template_id: Optional[int] = None
    industry_id: Optional[int] = None
    consent: bool = False        # 必须为 true —— 没有明确同意就不公开


@router.post("/publish")
def publish(body: PublishIn, user: User = Depends(get_current_user)):
    """把自己的成片投到广场。

    `consent` 必须由用户主动勾选：作品公开等于把自己的创作和店铺信息对外展示，
    这个决定只能用户自己做，不能靠默认值替他同意。
    """
    if not body.consent:
        raise HTTPException(400, "请先勾选同意公开展示，作品才会进入广场")
    with get_session() as s:
        job = s.get(EditRenderJob, body.render_job_id)
        if not job or job.user_id != user.id:
            raise HTTPException(404, "渲染任务不存在")
        if job.status != RenderStatus.DONE or not job.output_url:
            raise HTTPException(400, "这条任务还没有成片，无法发布")
        dup = s.exec(select(ShowcaseItem).where(
            ShowcaseItem.render_job_id == body.render_job_id)).first()
        if dup:
            if dup.status == ShowcaseStatus.OFFLINE:      # 撤回后可重新投稿
                dup.consented = True
                dup.consented_at = datetime.utcnow()
                dup.status = ShowcaseStatus.PENDING
                dup.title = (body.title or dup.title)[:255]
                dup.updated_at = datetime.utcnow()
                s.add(dup)
                s.commit()
                s.refresh(dup)
                return ok({"item": _item_out(dup, mine=True)}, "已重新提交，等待审核")
            raise HTTPException(400, "这条成片已经投过稿了")

        it = ShowcaseItem(
            user_id=user.id, render_job_id=job.id, project_id=job.project_id,
            template_id=body.template_id, industry_id=body.industry_id,
            title=(body.title or "").strip()[:255] or "未命名作品",
            description=(body.description or "").strip()[:1000],
            author_alias=(body.author_alias or "").strip()[:64],
            video_url=job.output_url, cover_url=job.cover_url,
            duration=job.duration or 0,
            consented=True, consented_at=datetime.utcnow(),
            status=ShowcaseStatus.PENDING)
        s.add(it)
        s.commit()
        s.refresh(it)
        return ok({"item": _item_out(it, mine=True)},
                  "已提交，运营审核通过后会出现在广场")


@router.get("/mine")
def my_items(user: User = Depends(get_current_user)):
    with get_session() as s:
        rows = s.exec(select(ShowcaseItem).where(ShowcaseItem.user_id == user.id)
                      .order_by(ShowcaseItem.id.desc()).limit(100)).all()
        return ok({"items": [_item_out(i, mine=True) for i in rows]})


@router.post("/items/{item_id}/withdraw")
def withdraw(item_id: int, user: User = Depends(get_current_user)):
    """撤回：用户随时可以让自己的作品下架，撤回即刻生效。"""
    with get_session() as s:
        it = s.get(ShowcaseItem, item_id)
        if not it or it.user_id != user.id:
            raise HTTPException(404, "作品不存在")
        it.consented = False
        it.status = ShowcaseStatus.OFFLINE
        it.updated_at = datetime.utcnow()
        s.add(it)
        s.commit()
        return ok({"ok": True}, "已从广场撤回")


# ---------------------------------------------------------------- 审核（运营）

@router.get("/admin/items")
def admin_items(status: str = "", limit: int = Query(50, ge=1, le=100),
                offset: int = Query(0, ge=0), admin: User = Depends(require_admin)):
    with get_session() as s:
        q = select(ShowcaseItem)
        if status:
            q = q.where(ShowcaseItem.status == status)
        rows = s.exec(q.order_by(ShowcaseItem.id.desc())
                      .offset(offset).limit(limit)).all()
        out = []
        for i in rows:
            d = _item_out(i, mine=True)
            d["user_id"] = i.user_id
            out.append(d)
        return ok({"items": out})


class ReviewIn(BaseModel):
    action: str                  # approve / reject / offline / feature / unfeature
    reason: str = ""


@router.post("/admin/items/{item_id}/review")
def review(item_id: int, body: ReviewIn, admin: User = Depends(require_admin)):
    with get_session() as s:
        it = s.get(ShowcaseItem, item_id)
        if not it:
            raise HTTPException(404, "作品不存在")
        act = body.action
        if act == "approve":
            if not it.consented:
                raise HTTPException(400, "用户已撤回授权，不能上架")
            it.status = ShowcaseStatus.APPROVED
            it.reject_reason = ""
        elif act == "reject":
            it.status = ShowcaseStatus.REJECTED
            it.reject_reason = (body.reason or "").strip()[:500] or "内容不符合展示规范"
        elif act == "offline":
            it.status = ShowcaseStatus.OFFLINE
        elif act == "feature":
            it.featured = True
        elif act == "unfeature":
            it.featured = False
        else:
            raise HTTPException(400, "未知操作")
        it.reviewed_by = admin.id
        it.reviewed_at = datetime.utcnow()
        it.updated_at = datetime.utcnow()
        s.add(it)
        s.commit()
        s.refresh(it)
        return ok({"item": _item_out(it, mine=True)}, "已处理")


# ---------------------------------------------------------------- 样板示例

def template_examples(session, template_id: int, limit: int = 3) -> list[dict]:
    """某样板下已公开的作品 —— 用来补上「样板没有片可看」的缺口。

    这也是广场对平台的价值：用户作品经同意后既给自己曝光，又成了样板的活示例。
    """
    rows = session.exec(select(ShowcaseItem).where(
        ShowcaseItem.template_id == template_id,
        ShowcaseItem.status == ShowcaseStatus.APPROVED,
        ShowcaseItem.consented == True)                                  # noqa: E712
        .order_by(ShowcaseItem.featured.desc(), ShowcaseItem.likes.desc())
        .limit(limit)).all()
    return [_item_out(i) for i in rows]
