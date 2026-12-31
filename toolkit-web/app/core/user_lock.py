"""账号锁定：状态判定 + 锁定/解锁事务 + 审计流水（配合 db.UserLock / db.UserLockLog）。

口径（与 SkBan 的区别，别混）：
  · SkBan  —— 只挡「烧平台 SK 的调用」，账号本身照常能登录、能用别的功能；
  · UserLock —— 挡**整个账号**：登录签发不了 token、已签发的会话当场作废、
    开放平台凭证同时失效。锁定时把两个口袋（真实余额 / 分销余额）清零。

清零不是「把钱销毁」，是「先冻住，账留着」：金额快照同时写进 UserLock（给解锁一键还原用）
和 UserLockLog（永久流水，事后有人来找就查这张表）。所以清零必须和写日志在**同一个事务**里，
中途崩了不能出现「钱没了但没记录」。

管理员账号不允许锁 —— 否则一次误操作就能把后台自己关在门外。
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlmodel import Session, select

from app.core.db import User, UserLock, UserLockLog

# 用户侧看到的提示。不写「余额已清零」——具体金额和原因走人工客服，接口不外泄运营口径。
LOCKED_DETAIL = "账号已被锁定，如有疑问请联系客服"


def get_lock(session: Session, user_id: int) -> UserLock | None:
    return session.exec(select(UserLock).where(UserLock.user_id == user_id)).first()


def is_locked(session: Session, user_id: int) -> bool:
    return get_lock(session, user_id) is not None


def locks_by_user(session: Session, user_ids: list[int]) -> dict[int, UserLock]:
    """批量取锁定态，供后台列表用：一次查完，不要每行查一次。"""
    if not user_ids:
        return {}
    rows = session.exec(select(UserLock).where(UserLock.user_id.in_(user_ids))).all()
    return {r.user_id: r for r in rows}


def lock_user(session: Session, user: User, admin: User, reason: str) -> UserLockLog:
    """锁定账号 + 余额清零 + 落审计流水。调用方负责 commit。

    重复锁定直接 409：第二次锁会把 UserLock 里的金额快照覆盖成 0，解锁就再也还不回去了。
    """
    if user.is_admin:
        raise HTTPException(422, "不能锁定管理员账号")
    if get_lock(session, user.id):
        raise HTTPException(409, "该账号已处于锁定状态")

    bal = round(user.balance or 0.0, 2)
    comm = round(user.commission_balance or 0.0, 2)
    user.balance = 0.0
    user.commission_balance = 0.0
    session.add(user)
    session.add(UserLock(user_id=user.id, reason=reason,
                         balance_cleared=bal, commission_cleared=comm,
                         created_by=admin.id, created_by_name=admin.username))
    log = UserLockLog(user_id=user.id, username=user.username, action="lock", reason=reason,
                      balance_before=bal, commission_before=comm,
                      balance_after=0.0, commission_after=0.0,
                      operator_id=admin.id, operator_name=admin.username)
    session.add(log)
    return log


def unlock_user(session: Session, user: User, admin: User, reason: str,
                restore_balance: bool) -> UserLockLog:
    """解锁账号（可选把锁定时清掉的余额还回去）+ 落审计流水。调用方负责 commit。

    还余额走的是「直接加回 User.balance」而不是 admin_recharge —— 后者会写一笔充值记录
    并给推荐人再结一次佣金，那是新充值的口径，退回冻结款不该重复分佣、也不该进营收报表。
    """
    lock = get_lock(session, user.id)
    if not lock:
        raise HTTPException(409, "该账号未被锁定")

    bal_before = round(user.balance or 0.0, 2)
    comm_before = round(user.commission_balance or 0.0, 2)
    if restore_balance:
        user.balance = round(bal_before + (lock.balance_cleared or 0.0), 2)
        user.commission_balance = round(comm_before + (lock.commission_cleared or 0.0), 2)
        session.add(user)

    session.delete(lock)
    log = UserLockLog(user_id=user.id, username=user.username, action="unlock", reason=reason,
                      balance_before=bal_before, commission_before=comm_before,
                      balance_after=round(user.balance or 0.0, 2),
                      commission_after=round(user.commission_balance or 0.0, 2),
                      restored=bool(restore_balance),
                      operator_id=admin.id, operator_name=admin.username)
    session.add(log)
    return log


def log_out(log: UserLockLog) -> dict:
    """审计流水行 → 接口出参。"""
    return {"id": log.id, "user_id": log.user_id, "username": log.username,
            "action": log.action, "reason": log.reason,
            "balance_before": round(log.balance_before, 2),
            "commission_before": round(log.commission_before, 2),
            "balance_after": round(log.balance_after, 2),
            "commission_after": round(log.commission_after, 2),
            "restored": bool(log.restored),
            "operator_id": log.operator_id, "operator_name": log.operator_name,
            "created_at": str(log.created_at)}
