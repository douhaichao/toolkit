"""视频超清计费：每人免费 N 次（终身累计），超出后按次从平台余额扣费。

与通用 billing.py 的按次/订阅不同——这里是「免费额度 + 按次兜底」的组合，且单价独立（¥1，
不复用全局 export_cost），故自成一模块。免费计数复用 Entitlement(tool='video-upscale') 的 used
（free 档终身累计、不做月度重置，正合「终身免费 N 次」语义）；付费从 User 余额扣（先分销后真实）。

用法（对齐 main._do_export 的 check→执行→consume）：
    grant = check(session, user)          # 事前校验，不足抛 BillingError（402）
    ...实际执行超分...
    consume(session, user, grant)         # 事后：free 自增已用；付费扣余额
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session

from app.core import settings_store as store
from app.core.billing import BillingError, get_or_create_entitlement
from app.core.config import settings
from app.core.db import User

TOOL_ID = "video-upscale"


def free_quota() -> int:
    return int(store.get_float("video_upscale_free_quota", settings.video_upscale_free_quota))


def price() -> float:
    return round(float(store.get_float("video_upscale_price", settings.video_upscale_price)), 2)


@dataclass
class Grant:
    billing: str              # free / per_use
    cost: float = 0.0
    entitlement_id: int | None = None


def quota_view(session: Session, user_id: int) -> dict:
    """给前端展示：免费额度 / 已用 / 剩余 / 单价 / 当前余额。"""
    ent = get_or_create_entitlement(session, user_id, TOOL_ID)
    quota = free_quota()
    used = min(ent.used, quota)
    u = session.get(User, user_id)
    bal = round((u.balance + u.commission_balance) if u else 0.0, 2)
    return {
        "free_quota": quota,
        "used": ent.used,
        "free_remaining": max(0, quota - ent.used),
        "price": price(),
        "balance": bal,
    }


def check(session: Session, user: User) -> Grant:
    """事前校验：免费额度内直接放行；用完则要求余额 ≥ 单价，否则抛 BillingError。"""
    ent = get_or_create_entitlement(session, user.id, TOOL_ID)
    if ent.used < free_quota():
        return Grant(billing="free", cost=0.0, entitlement_id=ent.id)
    cost = price()
    if cost <= 0:
        # 单价配 0 = 免费次数用完后仍免费（运营可这样临时全免）
        return Grant(billing="free", cost=0.0, entitlement_id=ent.id)
    if user.balance + user.commission_balance < cost:
        raise BillingError(
            f"免费 {free_quota()} 次已用完，按次超清需 ¥{cost}，当前余额 "
            f"¥{round(user.balance + user.commission_balance, 2)} 不足，请充值或开通套餐", code=402)
    return Grant(billing="per_use", cost=cost, entitlement_id=ent.id)


def consume(session: Session, user: User, grant: Grant) -> None:
    """事后扣减：free 自增 Entitlement.used；per_use 扣余额（先分销后真实）。仅在超分成功后调用。"""
    from datetime import datetime

    from app.core.db import Entitlement
    if grant.billing == "per_use":
        u = session.get(User, user.id)
        # 金额一律四舍五入到分（与 core/wallet、core/billing 同口径）
        use_comm = round(min(u.commission_balance, grant.cost), 2)
        u.commission_balance = round(u.commission_balance - use_comm, 2)
        u.balance = round(u.balance - (grant.cost - use_comm), 2)
        session.add(u)
    # 无论 free 还是 per_use 都累计 used：free 计免费次数；付费后 used 继续增长不影响判定，
    # 但为语义清晰只在 free 档累计（付费档 used 已 ≥ quota，再增无意义），这里统一 +1 亦无害。
    if grant.entitlement_id is not None:
        ent = session.get(Entitlement, grant.entitlement_id)
        if ent:
            ent.used += 1
            ent.updated_at = datetime.utcnow()
            session.add(ent)
    session.commit()
