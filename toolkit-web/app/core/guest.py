"""未登录游客：免登录下载的身份与额度。

2026-09 小程序改成「免费开放」：不登录也能解析并保存视频，每天 N 次；登录后不限次。
为了不让路过的人污染用户表（用户数/分销/会员统计全按 User 算），游客**不建 User**，
而是按微信 openid 记一行 GuestDevice —— 身份来自 wx.login 的 code2session，
前端伪造不了、清缓存也换不掉。

三件事都在本模块：
  · 发身份：`ensure()` 按 openid 取或建一行，返回随请求上行的 guest token；
  · 判额度：`check()` 读额度矩阵的 **anon** 档（app/core/free_download.daily_limit），
    0=该端不开放免登录下载、-1=不限、N=每天 N 次，UTC 零点惰性重置；
  · 记流水：`record()` 写 GuestUsage，成功的那次同时把当日计数 +1。

计数口径与登录用户相反：登录用户数 UsageRecord 的成功行（失败天然不占额度），
游客没有 UsageRecord，所以由 `record(status="success")` 显式 +1 —— 失败不加，
口径仍是「只有成功的下载才吃额度」。

⚠️ 视频号（registry 的 svip_only）与游客无关：它对外是下线工具，
`_validate_tool(allow_disabled=False)` 直接 404，游客拿不到，也就不必在这里再判一次。
"""
from __future__ import annotations

import logging
import secrets
from datetime import datetime

from fastapi import Header, HTTPException
from sqlmodel import select

from app.core import free_download
from app.core.db import GuestDevice, GuestUsage, get_session

logger = logging.getLogger("guest")

LEVEL = "anon"                  # 额度矩阵里游客那一行
DEFAULT_CLIENT = "miniapp"      # 目前只有小程序放开免登录


def _today() -> str:
    """当日日期串（UTC），与 free_download._today_start 同一日界。"""
    return datetime.utcnow().strftime("%Y-%m-%d")


def _view(g: GuestDevice) -> dict:
    """把 ORM 行拍成普通 dict —— 出了 session 再读属性会踩 detached。"""
    return {"id": g.id, "openid": g.openid, "token": g.token, "client": g.client,
            "quota_day": g.quota_day, "quota_used": g.quota_used,
            "user_id": g.user_id}


def ensure(openid: str, unionid: str | None = None,
           client: str = DEFAULT_CLIENT) -> dict:
    """按 openid 取或建游客身份，返回 `_view()`。

    token 只在建行时生成一次并长期复用：游客换设备/重装小程序时 openid 不变，
    额度也就跟着人走，重装清缓存换不出新的 10 次。
    """
    now = datetime.utcnow()
    with get_session() as s:
        g = s.exec(select(GuestDevice).where(GuestDevice.openid == openid)).first()
        if not g:
            g = GuestDevice(openid=openid, unionid=unionid or None,
                            token=secrets.token_urlsafe(32), client=client,
                            quota_day=_today())
        else:
            if unionid and not g.unionid:
                g.unionid = unionid
            g.client = client or g.client
            g.last_seen_at = now
        s.add(g)
        s.commit()
        s.refresh(g)
        return _view(g)


def resolve(token: str | None) -> dict | None:
    """guest token → 游客身份；无效返回 None（调用方决定是 401 还是按未识别处理）。"""
    t = (token or "").strip()
    if not t:
        return None
    with get_session() as s:
        g = s.exec(select(GuestDevice).where(GuestDevice.token == t)).first()
        return _view(g) if g else None


def get_guest(x_guest_token: str | None = Header(default=None)) -> dict:
    """FastAPI 依赖：免登录接口的游客身份，拿不到就 401。

    走独立请求头 `X-Guest-Token`，不占 Authorization —— 两者可以同时存在
    （用户登录后小程序仍留着游客身份），登录态一律优先，见各接口。
    """
    g = resolve(x_guest_token)
    if not g:
        raise HTTPException(401, "游客身份无效，请重新进入小程序")
    return g


def limit(client: str = DEFAULT_CLIENT) -> int:
    """该端给未登录游客的每日额度：-1 不限 / 0 不开放 / N 每天 N 次。"""
    return free_download.daily_limit(LEVEL, client)


def used_today(g: dict) -> int:
    """当日已用次数：跨日的旧计数按 0 算（真正的归零在 record() 里落库）。"""
    return int(g.get("quota_used") or 0) if g.get("quota_day") == _today() else 0


def quota_view(g: dict) -> dict:
    """给前端展示的额度：{enabled, unlimited, limit, used, remaining}。

    字段名与 /api/download-quota 对齐，小程序两条链路可以共用一段渲染代码。
    """
    n = limit(g.get("client") or DEFAULT_CLIENT)
    if n < 0:
        return {"enabled": True, "unlimited": True, "limit": -1, "free_daily": -1,
                "used": 0, "remaining": -1, "free_remaining": -1}
    if n == 0:
        return {"enabled": False, "unlimited": False, "limit": 0, "free_daily": 0,
                "used": 0, "remaining": 0, "free_remaining": 0}
    u = used_today(g)
    left = max(0, n - u)
    return {"enabled": True, "unlimited": False, "limit": n, "free_daily": n,
            "used": u, "remaining": left, "free_remaining": left}


def check(g: dict) -> None:
    """事前门禁：额度不够就抛 HTTPException（402 引导登录，403 本端没开放）。"""
    n = limit(g.get("client") or DEFAULT_CLIENT)
    if n == 0:
        raise HTTPException(403, "免登录下载暂未开放，请先登录后使用。")
    if n > 0 and used_today(g) >= n:
        raise HTTPException(402, f"今日免费次数已用完（{n} 次／天），登录后即可不限次使用。")


def record(guest_id: int, *, tool: str, link: str, title: str = "", size: int = 0,
           status: str = "success", detail: str = "",
           client: str = DEFAULT_CLIENT) -> None:
    """记一条游客流水；成功的那次同时把当日计数 +1（跨日先归零）。

    **本函数不抛异常**。它是记账，不是业务：写流水失败最多让运营少一行数据，
    绝不能把调用方正在返回的结果搞没。2026-09 就栽过一次——列宽 255 装不下解析报错，
    这句 INSERT 抛 1406，把「解析失败：<真正的原因>」整个换成了 500，
    用户看到的是 Internal Server Error，真正的失败原因谁也看不到。

    截断长度对齐 GuestUsage 的列宽（见 db.py 的 max_length），留一点余量。
    """
    today = _today()
    try:
        with get_session() as s:
            s.add(GuestUsage(guest_id=guest_id, tool=tool[:64], link=link[:1000],
                             title=title[:500], size=size, status=status[:32],
                             detail=detail[:500], client=client[:16]))
            if status == "success":
                g = s.get(GuestDevice, guest_id)
                if g:
                    if g.quota_day != today:
                        g.quota_day = today
                        g.quota_used = 0
                    g.quota_used += 1
                    g.total_downloads += 1
                    g.last_seen_at = datetime.utcnow()
                    s.add(g)
            s.commit()
    except Exception:  # noqa: BLE001
        # 计数没加上 = 这次成功的下载没占额度，宁可少扣也不能把结果弄丢
        logger.exception("游客流水写入失败 guest_id=%s tool=%s status=%s", guest_id, tool, status)


def attach_user(openid: str, user_id: int) -> None:
    """游客后来登录/注册成了某个账号：记一笔归属，只为运营看转化，不影响鉴权。

    与 record() 同理**不抛异常**：这是统计口径，登录成功与否不该被它决定。
    """
    if not openid or not user_id:
        return
    try:
        with get_session() as s:
            g = s.exec(select(GuestDevice).where(GuestDevice.openid == openid)).first()
            if g and g.user_id != user_id:
                g.user_id = user_id
                s.add(g)
                s.commit()
    except Exception:  # noqa: BLE001
        logger.exception("游客归属回填失败 openid=%s user_id=%s", openid[:8], user_id)
