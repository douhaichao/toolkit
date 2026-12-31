from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import delete, func
from sqlmodel import Session, select

from app.core import billing
from app.core.auth import get_current_user
from app.core.db import Entitlement, User, WalletTransaction, get_session
from app.tools.desktop_comment.models import DesktopCommentBinding, DesktopCommentExpansion
from app.tools.desktop_comment.schemas import BindingIn, BindingReconcileIn, ExpansionIn

class DesktopCommentRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()
        async def validated(request):
            try:
                return await handler(request)
            except RequestValidationError:
                raise HTTPException(422, '请求参数无效，请检查平台和请求编号；价格与账号额度由服务端确定') from None
        return validated


router = APIRouter(prefix="/api/desktop/comment", tags=["desktop-comment"], route_class=DesktopCommentRoute)
PLATFORMS = ("toutiao", "xiaohongshu", "douyin", "kuaishou", "bilibili")
EXPANSION_PRICE = 10.0


def _vip_active(session: Session, user: User) -> bool:
    # billing.user_level refreshes monthly counters and may commit internally.
    # This gate shares its entitlement/plan semantics, but must remain read-only
    # so it never releases the purchase/binding transaction's user row lock.
    if user.is_admin:
        return True
    ent = session.exec(select(Entitlement).where(
        Entitlement.user_id == user.id, Entitlement.tool == 'all',
    )).first()
    if ent is None or ent.plan_code != 'all' or (ent.expire_at and datetime.utcnow() >= ent.expire_at):
        return False
    plan = billing.get_plan(session, 'all')
    return bool(plan and (plan.is_unlimited or plan.monthly_quota < 0))


def _extra_groups(session: Session, user_id: int) -> int:
    return int(session.exec(select(func.count(DesktopCommentExpansion.id)).where(
        DesktopCommentExpansion.user_id == user_id)).one())


def _entitlements(session: Session, user: User) -> dict:
    extra = _extra_groups(session, user.id)
    limit = 1 + extra
    counts = dict(session.exec(
        select(DesktopCommentBinding.platform, func.count(DesktopCommentBinding.id))
        .where(DesktopCommentBinding.user_id == user.id)
        .group_by(DesktopCommentBinding.platform)
    ).all())
    current = session.get(User, user.id) or user
    return {
        "vip_active": _vip_active(session, current),
        "extra_groups": extra,
        "per_platform_limit": limit,
        "expansion_price": 10,
        "balance": round(float(current.balance or 0) + float(current.commission_balance or 0), 2),
        "platforms": [{"platform": p, "used": int(counts.get(p, 0)), "limit": limit} for p in PLATFORMS],
    }


@router.get("/entitlements")
def entitlements(user: User = Depends(get_current_user)):
    with get_session() as session:
        return _entitlements(session, user)


@router.post("/expansions")
def purchase_expansion(body: ExpansionIn, user: User = Depends(get_current_user)):
    request_id = str(body.request_id)
    with get_session() as session:
        current = session.exec(select(User).where(User.id == user.id).with_for_update()).first()
        if current is None or not _vip_active(session, current):
            raise HTTPException(403, "评论工作台仅限有效会员购买扩容")
        existing = session.exec(select(DesktopCommentExpansion).where(
            DesktopCommentExpansion.user_id == current.id,
            DesktopCommentExpansion.request_id == request_id,
        )).first()
        if existing is not None:
            return _entitlements(session, current)
        total = round(float(current.balance or 0) + float(current.commission_balance or 0), 2)
        if total < EXPANSION_PRICE:
            raise HTTPException(402, f"余额不足，扩容需 10 元，当前余额 {total:.2f} 元")

        amount_comm = round(min(float(current.commission_balance or 0), EXPANSION_PRICE), 2)
        amount_real = round(EXPANSION_PRICE - amount_comm, 2)
        current.commission_balance = round(float(current.commission_balance or 0) - amount_comm, 2)
        current.balance = round(float(current.balance or 0) - amount_real, 2)
        now = datetime.utcnow()
        txn = WalletTransaction(
            user_id=current.id, username=current.username, biz="desktop-comment-expansion",
            model="capacity-group", title="评论账号名额扩容", amount=EXPANSION_PRICE,
            final_cost=EXPANSION_PRICE, amount_comm=amount_comm, amount_real=amount_real,
            status="settled", task_ref=request_id,
            balance_after=round(current.balance + current.commission_balance, 2),
            channel="desktop", created_at=now, updated_at=now,
        )
        session.add(current)
        session.add(txn)
        session.flush()
        session.add(DesktopCommentExpansion(
            user_id=current.id, request_id=request_id, amount=EXPANSION_PRICE,
            wallet_transaction_id=txn.id,
        ))
        session.commit()
        return _entitlements(session, current)


@router.post("/bindings")
def claim_binding(body: BindingIn, user: User = Depends(get_current_user)):
    with get_session() as session:
        current = session.exec(select(User).where(User.id == user.id).with_for_update()).first()
        if current is None or not _vip_active(session, current):
            raise HTTPException(403, "评论工作台仅限有效会员使用，请先开通会员")
        existing = session.exec(select(DesktopCommentBinding).where(
            DesktopCommentBinding.user_id == current.id,
            DesktopCommentBinding.platform == body.platform,
            DesktopCommentBinding.binding_key == body.binding_key,
        )).first()
        if existing is not None:
            return {"ok": True}
        used = int(session.exec(select(func.count(DesktopCommentBinding.id)).where(
            DesktopCommentBinding.user_id == current.id,
            DesktopCommentBinding.platform == body.platform,
        )).one())
        if used >= 1 + _extra_groups(session, current.id):
            raise HTTPException(409, "该平台账号名额已满，请先扩容")
        session.add(DesktopCommentBinding(user_id=current.id, platform=body.platform,
                                          binding_key=body.binding_key))
        session.commit()
        return {"ok": True}


@router.post("/bindings/release")
def release_binding(body: BindingIn, user: User = Depends(get_current_user)):
    with get_session() as session:
        session.exec(delete(DesktopCommentBinding).where(
            DesktopCommentBinding.user_id == user.id,
            DesktopCommentBinding.platform == body.platform,
            DesktopCommentBinding.binding_key == body.binding_key,
        ))
        session.commit()
    return {"ok": True}


@router.post("/bindings/reconcile")
def reconcile_bindings(body: BindingReconcileIn, user: User = Depends(get_current_user)):
    current_keys = {(item.platform, item.binding_key) for item in body.bindings}
    with get_session() as session:
        current = session.exec(select(User).where(User.id == user.id).with_for_update()).first()
        if current is None:
            raise HTTPException(401, "登录状态无效，请重新登录")
        rows = session.exec(select(DesktopCommentBinding).where(
            DesktopCommentBinding.user_id == current.id,
        )).all()
        stale = [row for row in rows if (row.platform, row.binding_key) not in current_keys]
        for row in stale:
            session.delete(row)
        session.commit()
    return {"ok": True, "released": len(stale)}
