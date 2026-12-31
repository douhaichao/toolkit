"""运维动作：后台运维面板按顺序触发，或调度器自动触发。

每个动作幂等（可重复点），返回 {ok, message, data}，并落一条 OpsTask 记录供面板展示历史。
动作清单即前端运维面板的步骤顺序。
"""
from __future__ import annotations

from datetime import datetime

from sqlmodel import select

from app.core.config import settings
from app.core import settings_store as store
from app.core import cookie_health
from app.core.cookies import get_cookie, get_storage_state
from app.core.db import (get_session, create_all_tables, seed_plans, seed_cookies, seed_settings,
                         Setting, OpsTask, Plan, PlatformCookie)

# 顺序即运维面板步骤顺序
OPS_ACTIONS = [
    {"action": "init_db",         "label": "初始化/校验数据库", "danger": False,
     "desc": "补建缺失的表（不删数据）+ 补种默认套餐/凭证槽位/系统设置 + 校验连接"},
    {"action": "payment_check",   "label": "支付配置自检",     "danger": False,
     "desc": "检查虎皮椒 AppID/Secret 与站点域名是否配齐、是否仍为测试充值模式"},
    {"action": "wxmp_check",      "label": "小程序登录自检",   "danger": False,
     "desc": "检查小程序 AppID/AppSecret，并探明服务器出口 IP 是否在微信 IP 白名单内"
             "（登录报 40164 时点这里，会直接告诉你该把哪个 IP 加进白名单）"},
    {"action": "miniapp_free_open", "label": "应用小程序免费开放配置", "danger": False,
     "desc": "把小程序的下载额度改成「未登录游客每天 10 次、登录后不限次」"
             "（download_daily_anon_miniapp=10、download_daily_guest_miniapp=-1）。"
             "线上这两项早已播种进 setting 表，改代码默认值无效，点这里一次即可；"
             "想换成别的次数，去『系统设置 → 基础』直接改那两项"},
    {"action": "cookie_check",    "label": "各平台 cookie 校验", "danger": False,
     "desc": "检查 yuanbao/xhs/douyin 凭证是否已配置；元宝额外探活一次"},
    {"action": "health_check",    "label": "立即跑元宝健康检查", "danger": False,
     "desc": "探活元宝 cookie，失效则按配置推送 Server酱；结果写入健康状态"},
    {"action": "cleanup_exports", "label": "清理过期成品",     "danger": True,
     "desc": "删除超过保留时长的导出/下载文件，释放磁盘（不可恢复）"},
]


# ---------- 各动作 ----------
async def _init_db() -> dict:
    create_all_tables()  # 幂等 CREATE TABLE IF NOT EXISTS（补建 setting/opstask 等缺失表）
    with get_session() as s:
        seed_plans(s)
        seed_cookies(s)
        seed_settings(s)
    store.invalidate()
    with get_session() as s:
        plan_n = len(s.exec(select(Plan)).all())
        set_n = len(s.exec(select(Setting)).all())
        ck_n = len(s.exec(select(PlatformCookie)).all())
    return {"ok": True,
            "message": f"数据库就绪：套餐 {plan_n} 档、系统配置 {set_n} 项、凭证槽位 {ck_n} 个",
            "data": {"plans": plan_n, "settings": set_n, "cookies": ck_n}}


async def _payment_check() -> dict:
    appid = store.get_str("hupijiao_appid").strip()
    secret = store.get_str("hupijiao_secret").strip()
    domain = store.get_str("site_domain").strip()
    test_mode = store.get_bool("recharge_test_mode")
    warnings = []
    if not (appid and secret):
        warnings.append("虎皮椒 AppID/Secret 未配齐")
    if not (domain.startswith("http")):
        warnings.append("站点域名未配置或非 http(s)")
    if test_mode:
        warnings.append("当前为『充值测试模式』，未走真实支付")
    configured = bool(appid and secret and domain.startswith("http"))
    msg = "支付配置齐全" if configured and not test_mode else "；".join(warnings) or "支付配置齐全"
    return {"ok": configured, "message": msg,
            "data": {"appid_set": bool(appid), "secret_set": bool(secret),
                     "domain": domain, "test_mode": test_mode, "warnings": warnings}}


async def _wxmp_check() -> dict:
    """小程序登录自检。延迟导入 app.api.wx_miniapp：本模块被 app.api.main 在加载时导入，
    模块级反向依赖会绕成环。"""
    from app.api.wx_miniapp import diagnose

    res = await diagnose()
    return {"ok": bool(res.get("ok")), "message": res.get("message", ""), "data": res}


async def _miniapp_free_open() -> dict:
    """一键把小程序切到「免费开放」额度：游客 10 次/天、登录不限次。

    幂等：已经是这两个值就什么都不写，只回报当前状态。先补种设置项，
    否则新增的 anon 档在老库里根本没有行，写进去也读不到。
    """
    from app.core import free_download
    with get_session() as s:
        seed_settings(s)          # 幂等：只补新增 key（anon 那 5 项）
    store.invalidate()
    targets = {"download_daily_anon_miniapp": "10", "download_daily_guest_miniapp": "-1"}
    changed = []
    for key, val in targets.items():
        if str(int(store.get_float(key, getattr(settings, key, 0)))) != val:
            store.set_value(key, val)
            changed.append(f"{key}={val}")
    store.invalidate()
    m = free_download.limit_matrix()
    now = {lv: m[lv]["miniapp"] for lv in ("anon", "guest", "vip", "svip")}
    def _human(n):
        return "不限次" if n < 0 else ("不开放" if n == 0 else f"{n} 次/天")
    msg = ("小程序下载额度：未登录 " + _human(now["anon"]) + "、登录普通用户 " +
           _human(now["guest"]) + "、VIP " + _human(now["vip"]))
    msg += "（本次修改：" + "、".join(changed) + "）" if changed else "（本来就是这个值，未改动）"
    return {"ok": True, "message": msg, "data": {"miniapp": now, "changed": changed}}


async def _cookie_check() -> dict:
    platforms = []
    for plat in ("yuanbao", "xhs", "douyin"):
        configured = bool(get_cookie(plat) or get_storage_state(plat))
        platforms.append({"platform": plat, "configured": configured})
    y_status, y_detail = await cookie_health.probe()
    ok = y_status != "expired" and next(p["configured"] for p in platforms if p["platform"] == "yuanbao")
    parts = [f"{p['platform']}:{'已配' if p['configured'] else '未配'}" for p in platforms]
    msg = f"凭证 {'、'.join(parts)}；元宝探活：{y_status}（{y_detail}）"
    return {"ok": ok, "message": msg,
            "data": {"platforms": platforms, "yuanbao_probe": {"status": y_status, "detail": y_detail}}}


async def _health_check() -> dict:
    res = await cookie_health.run_and_notify(trigger="manual")
    return {"ok": res["ok"],
            "message": f"{res['status']} — {res['detail']}（推送={'是' if res['pushed'] else '否'}）",
            "data": res}


async def _cleanup_exports() -> dict:
    from app.tools.video_insight.operations import cleanup_media, cleanup_reports
    import asyncio
    await asyncio.to_thread(cleanup_media)
    await asyncio.to_thread(cleanup_reports)
    ttl_hours = int(getattr(settings, "result_ttl_hours", 24) or 24)
    cutoff = datetime.now().timestamp() - ttl_hours * 3600
    removed, freed = 0, 0
    for d in (settings.storage_dir, settings.download_dir):
        if not d.exists():
            continue
        for p in d.rglob("*"):
            try:
                if p.is_file() and p.stat().st_mtime < cutoff:
                    freed += p.stat().st_size
                    p.unlink()
                    removed += 1
            except Exception:  # noqa: BLE001
                pass
    return {"ok": True,
            "message": f"清理 {removed} 个过期文件，释放 {round(freed / 1024 / 1024, 2)} MB（保留时长 {ttl_hours}h）",
            "data": {"removed": removed, "freed_bytes": freed, "ttl_hours": ttl_hours}}


_DISPATCH = {
    "init_db": _init_db,
    "payment_check": _payment_check,
    "wxmp_check": _wxmp_check,
    "miniapp_free_open": _miniapp_free_open,
    "cookie_check": _cookie_check,
    "health_check": _health_check,
    "cleanup_exports": _cleanup_exports,
}


# ---------- 调度 / 记录 ----------
def _record(action: str, status: str, trigger: str, operator: str, msg: str) -> None:
    try:
        with get_session() as s:
            s.add(OpsTask(action=action, status=status, trigger=trigger, operator=operator,
                          result=(msg or "")[:500], finished_at=datetime.utcnow()))
            s.commit()
    except Exception:  # noqa: BLE001  opstask 表可能尚未建（首次 init_db 之前）
        pass


async def run_action(action: str, trigger: str = "manual", operator: str = "") -> dict:
    fn = _DISPATCH.get(action)
    if not fn:
        raise ValueError(f"未知运维动作: {action}")
    try:
        detail = await fn()
        status = "success" if detail.get("ok", True) else "failed"
    except Exception as e:  # noqa: BLE001
        detail = {"ok": False, "message": str(e), "data": {}}
        status = "failed"
    _record(action, status, trigger, operator, detail.get("message", ""))
    return {"action": action, "status": status,
            "message": detail.get("message", ""), "data": detail.get("data", {})}


def recent(limit: int = 20) -> list[dict]:
    try:
        with get_session() as s:
            rows = s.exec(select(OpsTask).order_by(OpsTask.id.desc()).limit(limit)).all()
            return [{"action": r.action, "status": r.status, "trigger": r.trigger,
                     "operator": r.operator, "result": r.result,
                     "created_at": str(r.created_at)} for r in rows]
    except Exception:  # noqa: BLE001
        return []
