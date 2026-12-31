"""下载额度：按「用户等级 × 客户端」配置的每日下载上限。

背景：下载原本严格是会员功能（`billing.check` 里 free 档配额为 0，用完直接引导开通），
会员则不限次。2026-09 改成一张可运营的矩阵——**4 个等级 × 5 个端 = 20 个配置项**，
全部在云后台『系统设置 → 下载额度』维护，改完即时生效、不用发版：

              小程序 miniapp   网页 web   桌面 desktop   App mobile   OpenAPI
  未登录 anon       10            0          0            0            0
  免费用户 guest     -1            0          0            0            0
  VIP               -1           -1         -1           -1           -1
  SVIP              -1           -1         -1           -1           -1

2026-09 小程序改成「免费开放」后这张表多了一行 anon（未登录游客，见 app/core/guest.py）：
游客每天 10 次、登录即不限次（guest_miniapp 从 50 改成 -1）。⚠️ 这两个值线上都已播种进
setting 表，改 config.py 的默认值对既有部署无效 —— 去云后台『系统设置 → 基础』改，
或点运维面板的「应用小程序免费开放配置」按钮（app/core/ops.py 的 miniapp_free_open）。

取值语义（三档统一，别再引入第四种含义）：
  · -1  不限次数（VIP/SVIP 的默认值 = 维持「开通后不限次」的产品承诺）
  ·  0  该等级在该端**不能下载**（免费用户的默认值 = 回到「必须是有效会员」）
  ·  N  每天 N 次，UTC 零点重置

覆盖顺序：后台『系统设置』> WXV_DOWNLOAD_DAILY_<等级>_<端> 环境变量 > config.Settings
默认值（anon_miniapp 10、guest_miniapp -1，其余 anon/guest 项 0，vip/svip 一律 -1）。

「等级」用 billing.user_level 的口径：guest / vip / svip，**会员过期即掉回 guest**；
anon 不在 billing 口径里，它是「连账号都没有」的游客，判定与计数都在 app/core/guest.py。
「端」由 auth.get_client 从登录会话判定（各客户端登录时传的 channel），权威、伪造不了。

**视频号（registry 的 svip_only）在各端工作区只对 SVIP 开放**——它先过这道，再吃该等级的
额度。腾讯对视频号查得严，放开普通平台下载时绝不能把它一起带出去，见 decide() 第 2 步。
唯一例外是开放平台（端 = openapi，AK/SK 调用）：会员有效（VIP／SVIP）即可用，2026-10-02
用户批准，判定集中在 channels_allowed()。

计数口径：`today_downloads()` 数今日**成功**的下载记录（UsageRecord），所以失败不占额度
（`_do_export` 只在成功时写 success 行）。额度和用量都按端独立统计。

为什么不复用 oss_billing 的每日 50 次：那个计数是**所有附件操作共享**的（图片放大、
文本解析高速档都在扣），拿它当「下载 N 次」会被别的功能吃掉额度，用户看到的剩余次数对不上。
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func
from sqlmodel import Session, select

from app.core import settings_store as store
from app.core.config import settings
from app.core.db import UsageRecord

UNLIMITED = -1           # 配置值为负 = 不限次数
LIMIT_FALLBACK = 0       # 连 settings 都取不到时的兜底：按「不能下载」处理（最保守）

DEFAULT_CLIENT = "web"   # 判不出端时按网页端算
LEVELS = ("anon", "guest", "vip", "svip")
# guest/vip/svip 与 billing.user_level 的三级身份一致；anon 是**未登录游客**，
# 它不来自 billing（游客压根没有 User），只由 app/core/guest.py 的免登录下载链路使用。

DENY_CHANNELS = "视频号下载仅对 SVIP 开放，请联系客服开通。"


def channels_allowed(level: str, client: str = DEFAULT_CLIENT) -> bool:
    """视频号（svip_only）门禁的唯一口径：工作区各端只给有效 SVIP；开放平台（openapi）
    会员有效即可（VIP／SVIP，2026-10-02 用户批准）。游客与会员过期（guest）一律不行。"""
    return level == "svip" or (client == "openapi" and level == "vip")
DENY_BY_LEVEL = {
    "anon": "本端未开放免登录下载，请先登录。",
    "guest": "会员已过期或未开通，下载功能暂不可用，请先开通会员。",
    "vip": "当前套餐在本端暂不支持下载，请联系客服。",
    "svip": "当前套餐在本端暂不支持下载，请联系客服。",
}


def setting_key(level: str, client: str) -> str:
    """该「等级 × 端」对应的配置项 key。

    等级与端都收敛到已知取值，拼错/伪造不会变出一个新配置项（读不到 → 兜底为 0 = 禁止）。
    """
    from app.core import session_store
    lv = (level or "").strip().lower()
    if lv not in LEVELS:
        lv = "guest"
    c = (client or "").strip().lower()
    if c not in session_store.CHANNELS:
        c = DEFAULT_CLIENT
    return f"download_daily_{lv}_{c}"


def daily_limit(level: str, client: str = DEFAULT_CLIENT) -> int:
    """该「等级 × 端」的每日下载上限：-1 不限 / 0 禁止 / N 每天 N 次。

    负数一律归一成 -1，免得 -3、-99 这种脏值在别处被当成别的意思。
    """
    key = setting_key(level, client)
    v = int(store.get_float(key, getattr(settings, key, LIMIT_FALLBACK)))
    return UNLIMITED if v < 0 else v


def limit_matrix() -> dict:
    """整张额度矩阵 {level: {client: N}}，供后台总览与排障。"""
    from app.core import session_store
    return {lv: {c: daily_limit(lv, c) for c in session_store.CHANNELS} for lv in LEVELS}


@dataclass
class Verdict:
    """一次下载门禁的判定结果。

    free_quota=True 表示「本次走的是免费用户的额度」——调用方据此跳过 OSS 存储费，
    否则免费用户在 oss_free_daily 用尽后会被扣 ¥/次，说好的免费就成了假的。
    会员（vip/svip）仍走原来的 billing.check + 存储费，本模块只额外加一道日限。
    """
    allowed: bool
    free_quota: bool = False
    code: int = 0          # allowed=False 时的 HTTP 状态码
    message: str = ""


def decide(*, is_admin: bool, level: str, svip_only: bool,
           limit: int, used_today: int, client: str = DEFAULT_CLIENT) -> Verdict:
    """纯判定：给定身份与额度，本次下载放不放行。不碰库、不读配置，便于穷举测试。

    参数：
      is_admin    管理员（恒放行、不计额度）
      level       guest / vip / svip（billing.user_level，会员过期已掉回 guest）
      svip_only   本工具是否「对外下线、仅 SVIP」（目前只有视频号）
      limit       该等级在该端的每日上限：-1 不限 / 0 禁止 / N 每天 N 次
      used_today  该用户在当前端今日已成功下载次数
      client      当前端（web/desktop/miniapp/mobile/openapi），只影响视频号门禁
    """
    if is_admin:
        return Verdict(allowed=True)

    # 视频号：工作区非 SVIP 一律拒，开放平台放行会员（见 channels_allowed）。通过之后仍吃该等级的额度。
    if svip_only and not channels_allowed(level, client):
        return Verdict(allowed=False, code=403, message=DENY_CHANNELS)

    if limit == 0:
        return Verdict(allowed=False, code=403,
                       message=DENY_BY_LEVEL.get(level, DENY_BY_LEVEL["guest"]))

    if limit > 0 and used_today >= limit:
        if level == "guest":
            msg = f"今日免费下载已用完（{limit} 次／天），开通会员即可获得更高额度。"
        else:
            msg = f"今日下载已达上限（{limit} 次／天），请明天再试或联系客服。"
        return Verdict(allowed=False, code=402, message=msg)

    # limit < 0（不限）或 used_today < limit → 放行
    return Verdict(allowed=True, free_quota=(level == "guest"))


def _today_start() -> datetime:
    """今日 UTC 日界零点——与 oss_billing._today_start 同源，保证各处日限判定一致。"""
    return datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)


def today_downloads(session: Session, user_id: int, client: str = DEFAULT_CLIENT) -> int:
    """当前端今日成功的下载次数。

    只数下载类工具（registry 里登记的平台），把视频放大等同样写 UsageRecord 的
    业务排除在外——否则用户放大几个视频就会莫名其妙少掉几次下载额度。
    """
    from app.tools import registry
    n = session.exec(
        select(func.count(UsageRecord.id)).where(
            UsageRecord.user_id == user_id,
            UsageRecord.status == "success",
            UsageRecord.tool.in_(registry.download_tool_ids()),   # type: ignore[attr-defined]
            UsageRecord.channel == setting_key("guest", client).rsplit("_", 1)[-1],
            UsageRecord.created_at >= _today_start(),
        )
    ).one()
    return int(n)


def quota_view(session: Session, user_id: int, *, level: str, is_admin: bool,
               client: str = DEFAULT_CLIENT) -> dict:
    """给前端展示：{client, level, limit, unlimited, enabled, used, remaining}。

    unlimited=True 时前端只说「不限次数」，不显示剩余。
    used 是当前端的当日下载数，各端互不占用额度。
    """
    lv = "svip" if is_admin else level
    limit = UNLIMITED if is_admin else daily_limit(lv, client)
    # free_daily/free_remaining 保留给已发布的小程序客户端；limit/remaining 是矩阵版字段。
    base = {"client": client, "level": lv, "limit": limit, "free_daily": limit}
    if limit < 0:
        return {**base, "unlimited": True, "enabled": True, "used": 0,
                "remaining": -1, "free_remaining": -1}
    if limit == 0:
        return {**base, "unlimited": False, "enabled": False, "used": 0,
                "remaining": 0, "free_remaining": 0}
    used = today_downloads(session, user_id, client)
    remaining = max(0, limit - used)
    return {**base, "unlimited": False, "enabled": True,
            "used": used, "remaining": remaining, "free_remaining": remaining}
