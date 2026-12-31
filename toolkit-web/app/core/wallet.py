"""代理模式钱包：实时预扣 → 结算 / 退款（仿 New API 的 PreConsume/PostConsume 设计）。

用法（对齐 billing 的事前/事后两段式，但钱在「事前」就划走，杜绝并发透支）：
    txn = pre_consume(session, user_id, biz=..., model=..., title=..., amount=...)  # 402 余额不足
    ...提交云任务成功 → bind_task(session, txn.id, task_ref)
    ...任务成功 → settle(session, txn.id[, final_cost])   # 差额多退少补
    ...任务失败 → refund(session, txn.id, reason)          # 原路全额退回

并发安全：对 user 行 SELECT ... FOR UPDATE（仅 MySQL，本项目唯一支持库），
同一用户的扣/退串行化；扣款顺序与 billing.consume 一致——先分销余额后真实余额，
退款按流水记录的 amount_comm/amount_real 原路退。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from sqlmodel import Session, select
from sqlalchemy import func

from app.core.billing import BillingError
from app.core.db import User, WalletTransaction


def _locked_user(session: Session, user_id: int) -> User:
    """行锁取用户（FOR UPDATE）：钱包扣退期间串行化同一用户的并发请求。"""
    u = session.exec(select(User).where(User.id == user_id).with_for_update()
                     .execution_options(populate_existing=True)).first()
    if not u:
        raise BillingError("用户不存在", code=404)
    return u


def total_balance(u: User) -> float:
    return round(u.balance + u.commission_balance, 2)


def pre_consume(session: Session, user_id: int, *, biz: str, model: str = "",
                title: str = "", amount: float, task_ref: str = "",
                channel: str = "desktop", note: str = "") -> WalletTransaction:
    """预扣：余额不足抛 BillingError(402)；成功即落一条 pending 流水并 commit。"""
    amount = round(max(0.0, float(amount)), 2)
    u = _locked_user(session, user_id)
    if total_balance(u) < amount:
        raise BillingError(
            f"余额不足：本次需 ¥{amount}，当前余额 ¥{total_balance(u)}。"
            "请到网页端「控制台」充值后再试", code=402)
    use_comm = round(min(u.commission_balance, amount), 2)
    use_real = round(amount - use_comm, 2)
    u.commission_balance = round(u.commission_balance - use_comm, 2)
    u.balance = round(u.balance - use_real, 2)
    txn = WalletTransaction(
        user_id=user_id, username=u.username, biz=biz, model=(model or "")[:120],
        title=(title or "")[:120], amount=amount, amount_comm=use_comm, amount_real=use_real,
        status="pending", task_ref=(task_ref or "")[:120],
        balance_after=total_balance(u), channel=channel, note=(note or "")[:200])
    session.add(u)
    session.add(txn)
    session.commit()
    session.refresh(txn)
    return txn


def bind_task(session: Session, txn_id: int, task_ref: str) -> None:
    """提交云任务成功后回填任务 id（供轮询端点按 task_ref 找到这笔预扣）。"""
    txn = session.get(WalletTransaction, txn_id)
    if txn:
        txn.task_ref = (task_ref or "")[:120]
        txn.updated_at = datetime.utcnow()
        session.add(txn)
        session.commit()


def settle(session: Session, txn_id: int, *, final_cost: Optional[float] = None) -> None:
    """结算：final_cost 缺省=预扣额（定价固定的生成类）；有差额则多退少补后落定。幂等。"""
    txn = session.get(WalletTransaction, txn_id)
    if not txn or txn.status != "pending":
        return
    u = _locked_user(session, txn.user_id)
    # Another poll may have completed while we waited for the user lock. Use a
    # locking CURRENT read (not a repeatable-read snapshot) and refresh identity
    # map state before any credit. Every wallet mutation locks user then txn.
    txn = session.exec(select(WalletTransaction).where(WalletTransaction.id == txn_id)
                       .with_for_update().execution_options(populate_existing=True)).first()
    if not txn or txn.status != "pending":
        session.commit()
        return
    final = round(txn.amount if final_cost is None else max(0.0, float(final_cost)), 2)
    diff = round(txn.amount - final, 2)
    if diff > 0:
        # 多退：优先退回真实余额（真实钱先回），余下退分销
        back_real = round(min(txn.amount_real, diff), 2)
        u.balance = round(u.balance + back_real, 2)
        u.commission_balance = round(u.commission_balance + (diff - back_real), 2)
    elif diff < 0:
        # 少补：补扣部分先吃分销、再吃真实（与预扣同序；允许极小额透支，不再拦）
        extra = -diff
        use_comm = round(min(u.commission_balance, extra), 2)
        u.commission_balance = round(u.commission_balance - use_comm, 2)
        u.balance = round(u.balance - (extra - use_comm), 2)
    txn.final_cost = final
    txn.status = "settled"
    txn.balance_after = total_balance(u)
    txn.updated_at = datetime.utcnow()
    session.add(u)
    session.add(txn)
    session.commit()


def refund(session: Session, txn_id: int, *, reason: str = "") -> None:
    """全额退回（任务失败/提交失败）：按预扣时的口袋拆分原路退。幂等。"""
    txn = session.get(WalletTransaction, txn_id)
    if not txn or txn.status != "pending":
        return
    u = _locked_user(session, txn.user_id)
    txn = session.exec(select(WalletTransaction).where(WalletTransaction.id == txn_id)
                       .with_for_update().execution_options(populate_existing=True)).first()
    if not txn or txn.status != "pending":
        session.commit()
        return
    u.commission_balance = round(u.commission_balance + txn.amount_comm, 2)
    u.balance = round(u.balance + txn.amount_real, 2)
    txn.final_cost = 0.0
    txn.status = "refunded"
    txn.error = (reason or "")[:200]
    txn.balance_after = total_balance(u)
    txn.updated_at = datetime.utcnow()
    session.add(u)
    session.add(txn)
    session.commit()


def list_transactions(session: Session, user_id: int, limit: int = 20, offset: int = 0) -> dict:
    limit = min(max(int(limit), 1), 100)
    offset = max(int(offset), 0)
    total = int(session.exec(
        select(func.count(WalletTransaction.id)).where(WalletTransaction.user_id == user_id)).one())
    rows = session.exec(
        select(WalletTransaction).where(WalletTransaction.user_id == user_id)
        .order_by(WalletTransaction.id.desc()).offset(offset).limit(limit)).all()
    return {"total": total, "rows": [{
        "id": r.id, "biz": r.biz, "model": r.model, "title": r.title,
        "amount": r.amount, "final_cost": r.final_cost, "status": r.status,
        "task_ref": r.task_ref, "balance_after": r.balance_after,
        "note": r.note, "error": r.error, "created_at": str(r.created_at),
    } for r in rows]}


def stale_pendings(session: Session, user_id: int, *, older_than_minutes: int = 20,
                   cap: int = 5) -> list[WalletTransaction]:
    """滞留的预扣流水（用户关了软件没轮询到终态）：供惰性对账（查云侧任务后结算/退款）。"""
    cutoff = datetime.utcnow() - timedelta(minutes=older_than_minutes)
    return list(session.exec(
        select(WalletTransaction).where(
            WalletTransaction.user_id == user_id,
            WalletTransaction.status == "pending",
            WalletTransaction.created_at < cutoff,
        ).order_by(WalletTransaction.id).limit(cap)).all())
