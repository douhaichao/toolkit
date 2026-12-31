"""平台 SK 消耗记账 + 风控判定（配合 db.SkUsage / db.SkBan）。

链路：桌面端动用「平台内置 Key」前先 POST /api/sk-usage/report（事前记账），服务端在此
判定放行/拒绝（被限制 / 超每日次数上限即拒），客户端拿到 denied 就不再发起云调用；
服务器侧烧平台 Key 的接口（transcribe-bailian 等）调用 check_and_record 同样记账+拦截。
估算成本仅供后台风控排序参考（按下方单价常量粗估），不是对账依据。
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlmodel import Session, select
from sqlalchemy import func

from app.core.config import settings
from app.core.db import SkBan, SkUsage, User

# 各功能单位与估算单价（元/单位）。粗估值，用于后台成本排序；调价改这里即可。
FEATURES = {
    "asr_cloud":      {"unit": "seconds", "price": 0.29 / 3600, "label": "在线语音识别"},
    "tts":            {"unit": "chars",   "price": 2.0 / 10000,  "label": "TTS 配音"},
    "voice_enroll":   {"unit": "times",   "price": 1.0,          "label": "声音复刻"},
    "retalk":         {"unit": "seconds", "price": 0.5,          "label": "对口型合成"},
    "video_analysis": {"unit": "seconds", "price": 0.29 / 3600,  "label": "视频转文本(百炼)"},
    "key_fetch":      {"unit": "times",   "price": 0.0,          "label": "内置Key下发"},
}


def est_cost(feature: str, units: float) -> float:
    f = FEATURES.get(feature)
    return round((f["price"] if f else 0.0) * max(0.0, float(units or 0)), 4)


def is_banned(session: Session, user_id: int) -> SkBan | None:
    return session.exec(select(SkBan).where(SkBan.user_id == user_id)).first()


def _today_count(session: Session, user_id: int) -> int:
    """今日（UTC 日界）已记账次数——日限判定用。key_fetch 不计入（拿 Key 不算消耗）。"""
    start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    n = session.exec(
        select(func.count(SkUsage.id)).where(
            SkUsage.user_id == user_id,
            SkUsage.status == "used",
            SkUsage.feature != "key_fetch",
            SkUsage.created_at >= start,
        )
    ).one()
    return int(n)


def check_and_record(session: Session, user: User, *, feature: str, model: str = "",
                     units: float = 0.0, note: str = "", channel: str = "desktop") -> tuple[bool, str]:
    """风控判定 + 记账（一次完成）。返回 (allowed, reason)。

    拒绝时也落一条 status=denied 的记录——「撞墙」行为本身就是重要的风控信号。
    管理员不受限制（自己人调试）。
    """
    from app.core import settings_store as store

    f = FEATURES.get(feature)
    unit_type = f["unit"] if f else ""
    row = SkUsage(user_id=user.id, username=user.username, feature=feature, model=(model or "")[:120],
                  units=float(units or 0), unit_type=unit_type, est_cost=est_cost(feature, units),
                  note=(note or "")[:200], channel=channel)

    allowed, reason = True, ""
    if not user.is_admin:
        if is_banned(session, user.id):
            allowed, reason = False, "该账号已被限制使用平台内置 AI 能力，请联系客服"
        else:
            limit = int(store.get_float("sk_daily_limit", settings.sk_daily_limit))
            if limit > 0 and feature != "key_fetch" and _today_count(session, user.id) >= limit:
                allowed, reason = False, f"今日平台 AI 能力使用已达上限（{limit} 次），请明天再试"
    row.status = "used" if allowed else "denied"
    session.add(row)
    session.commit()
    return allowed, reason


def summary(session: Session, days: int = 7) -> list[dict]:
    """按用户聚合近 N 天用量：总次数、拒绝次数、估算成本、各功能次数、最近时间、是否已限制。"""
    since = datetime.utcnow() - timedelta(days=max(1, min(days, 90)))
    rows = session.exec(select(SkUsage).where(SkUsage.created_at >= since)).all()
    by_user: dict[int, dict] = {}
    for r in rows:
        u = by_user.setdefault(r.user_id, {
            "user_id": r.user_id, "username": r.username, "count": 0, "denied": 0,
            "est_cost": 0.0, "features": {}, "last_at": None,
        })
        if r.status == "denied":
            u["denied"] += 1
            continue
        if r.feature != "key_fetch":
            u["count"] += 1
        u["est_cost"] = round(u["est_cost"] + (r.est_cost or 0.0), 4)
        u["features"][r.feature] = u["features"].get(r.feature, 0) + 1
        ts = str(r.created_at)
        if not u["last_at"] or ts > u["last_at"]:
            u["last_at"] = ts
    banned = {b.user_id for b in session.exec(select(SkBan)).all()}
    out = list(by_user.values())
    for u in out:
        u["banned"] = u["user_id"] in banned
    out.sort(key=lambda x: x["est_cost"], reverse=True)   # 花得多的排前面（风险优先看）
    return out
