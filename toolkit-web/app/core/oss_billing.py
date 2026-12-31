"""OSS 附件存储计费：统一规则，不分 CYOK / 代理模式。

只要开通服务，所有附件一律存平台官方 OSS。计费口径**唯一**：
  · 每个用户每天前 oss_free_daily（默认 50）次附件操作免费；
  · 超出后每次 oss_price_per_use（默认 0.1 元）从钱包扣（先分销余额后真实余额，复用 wallet）；
  · 按 UTC 日界零点重置。管理员不计费。

与 AI 计算计费相互独立：CYOK 模式只收本存储费；代理模式在本存储费之外另按价目收模型计算费。

所有「走平台 OSS 的附件上传/下载/中转」都应先过 charge_attachment（拿不到额度/余额即 402）：

    from app.core import oss_billing
    with get_session() as s:
        u = s.get(User, user_id)
        ticket = oss_billing.charge_attachment(s, u, kind="upscale", title=name)  # 402 余额不足
    try:
        ...做 OSS 操作...
        with get_session() as s: oss_billing.settle(s, ticket)   # 成功：结算存储费
    except Exception:
        with get_session() as s: oss_billing.void(s, ticket)     # 失败：退款并不占当日额度
        raise

计数只统计 status='used' 的行；创建即占额度，void 后回退（退款 + 置 'void'）。
"""
from __future__ import annotations

from datetime import datetime

from sqlmodel import Session, select
from sqlalchemy import func

from app.core import settings_store as store
from app.core import wallet
from app.core.config import settings
from app.core.db import OssUsage, User

# 兜底默认（后台『系统设置 → 存储』可调，改动即时生效）：
FREE_DAILY_DEFAULT = 50
PRICE_PER_USE_DEFAULT = 0.1

BIZ = "oss-storage"   # WalletTransaction.biz：存储费与模型计算费在账单里区分


def free_daily() -> int:
    """每人每日免费附件次数（0=一律收费；负数视为 0）。"""
    v = int(store.get_float("oss_free_daily", getattr(settings, "oss_free_daily", FREE_DAILY_DEFAULT)))
    return max(0, v)


def price_per_use() -> float:
    """超额后每次存储费（元），向下不为负。"""
    v = float(store.get_float("oss_price_per_use", getattr(settings, "oss_price_per_use", PRICE_PER_USE_DEFAULT)))
    return round(max(0.0, v), 2)


def _today_start() -> datetime:
    """今日 UTC 日界零点——与 sk_usage._today_count 同源，保证日限判定一致。"""
    return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)


def today_used(session: Session, user_id: int) -> int:
    """今日已占额度的附件操作次数（只算 status='used'；void 的不计）。"""
    n = session.exec(
        select(func.count(OssUsage.id)).where(
            OssUsage.user_id == user_id,
            OssUsage.status == "used",
            OssUsage.created_at >= _today_start(),
        )
    ).one()
    return int(n)


def quota_view(session: Session, user_id: int) -> dict:
    """给前端展示：每日免费数 / 今日已用 / 剩余免费 / 超额单价。"""
    free = free_daily()
    used = today_used(session, user_id)
    return {
        "free_daily": free,
        "used": used,
        "free_remaining": max(0, free - used),
        "price_per_use": price_per_use(),
    }


def charge_attachment(session: Session, user: User, *, kind: str,
                      title: str = "", channel: str = "desktop") -> OssUsage:
    """占用一次附件额度：前 free_daily 次免费，之后每次预扣 price_per_use（余额不足抛 BillingError(402)）。

    返回一张 ticket（OssUsage 行）；调用方在 OSS 操作成功后 settle(ticket)、失败后 void(ticket)。
    收费笔的 WalletTransaction 先落 pending（预扣），随 settle/void 结算或退回。管理员不计费。
    """
    free = free_daily()
    price = price_per_use()
    used = today_used(session, user.id)
    billed = (not getattr(user, "is_admin", False)) and used >= free and price > 0

    txn_id = None
    amount = 0.0
    if billed:
        # 预扣（pending）：余额不足在此抛 BillingError(402)，附件操作不会开始。
        txn = wallet.pre_consume(
            session, user.id, biz=BIZ, model="",
            title=(title or f"附件存储费 · {kind}")[:120],
            amount=price, channel=channel, note=f"oss:{kind}")
        txn_id = txn.id
        amount = price

    row = OssUsage(
        user_id=user.id, username=user.username, kind=(kind or "")[:40],
        title=(title or "")[:120], billed=billed, amount=amount,
        txn_id=txn_id, status="used", channel=channel)
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def _ticket_id(ticket) -> int | None:
    if ticket is None:
        return None
    return ticket.id if isinstance(ticket, OssUsage) else int(ticket)


def settle(session: Session, ticket) -> None:
    """附件操作成功：结算收费笔（固定额，无差额）。免费笔无需处理。幂等。"""
    tid = _ticket_id(ticket)
    if tid is None:
        return
    row = session.get(OssUsage, tid)
    if not row or row.status != "used":
        return
    if row.billed and row.txn_id:
        wallet.settle(session, row.txn_id)


def void(session: Session, ticket) -> None:
    """附件操作失败：退回已预扣的存储费并把该行置 'void'（不占当日免费额度）。幂等。"""
    tid = _ticket_id(ticket)
    if tid is None:
        return
    row = session.get(OssUsage, tid)
    if not row or row.status != "used":
        return
    if row.billed and row.txn_id:
        wallet.refund(session, row.txn_id, reason="附件操作失败，存储费退回")
    row.status = "void"
    row.amount = 0.0
    session.add(row)
    session.commit()
