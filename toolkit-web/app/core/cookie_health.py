"""元宝 cookie 健康检查核心：探活 + 失效告警。

供三处复用：应用内调度器（每日自动）、后台运维面板（手动触发）、CLI 脚本。
判定保守：只有接口 401/403 才判『失效』；探针链接自身报错或网络异常都不误报。
配置（探针链接、Server酱 key）走 settings_store（DB 优先、.env 兜底）。
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import httpx

from app.core.config import settings
from app.core import settings_store as store
from app.core.cookies import get_cookie
from app.resolve.resolver import parse_share_url, CookieExpired, ResolveError

_DATA_DIR: Path = settings.log_dir.parent          # ./data
STATUS_FILE = _DATA_DIR / "yuanbao_cookie_status.json"


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load_status() -> dict:
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _save_status(data: dict) -> None:
    try:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATUS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


async def probe() -> tuple[str, str]:
    """返回 (status, detail)，status ∈ {ok, expired, unknown}。"""
    probe_url = store.get_str("yuanbao_probe_url").strip()
    if not probe_url:
        return "unknown", "未配置探针链接（系统设置 → 运维 → 元宝探针链接）"
    cookie = get_cookie("yuanbao")
    if not cookie:
        # 『尚未配置』不等于『已失效』：判 unknown，避免误发失效告警
        return "unknown", "尚未在『凭证维护』配置元宝 cookie"
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, trust_env=False) as client:
        try:
            await parse_share_url(client, probe_url, cookie)
            return "ok", "解析接口正常返回，登录态有效"
        except CookieExpired as e:
            return "expired", str(e)
        except ResolveError as e:
            # 接口认了登录态，只是探针链接本身解析失败 → cookie 仍有效
            return "ok", f"登录态有效（探针链接非鉴权类报错：{e}）"
        except httpx.HTTPError as e:
            return "unknown", f"网络异常，无法判定：{e}"


async def _push_serverchan(title: str, desp: str) -> bool:
    key = store.get_str("serverchan_key").strip()
    if not key:
        return False
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post(f"https://sctapi.ftqq.com/{key}.send",
                             data={"title": title, "desp": desp})
            return (r.json() or {}).get("code") == 0
    except Exception:  # noqa: BLE001
        return False


async def run_and_notify(trigger: str = "manual") -> dict:
    """探活 → 更新状态文件 → 失效/恢复时推 Server酱。返回结构化结果。"""
    status, detail = await probe()
    prev = _load_status()
    now = _now()
    prev_alerted = bool(prev.get("alerted"))   # 是否处于『已告警待恢复』态
    cur = {
        "last_checked": now,
        "last_status": status,
        "last_ok_at": now if status == "ok" else prev.get("last_ok_at", ""),
        "consecutive_fail": (int(prev.get("consecutive_fail", 0)) + 1) if status == "expired" else 0,
        "alerted": prev_alerted,               # 默认沿用（unknown 那天不改变告警态）
    }

    pushed = False
    if status == "expired":
        last_ok = prev.get("last_ok_at") or "（无记录）"
        pushed = await _push_serverchan(
            "⚠️ 元宝 cookie 已失效，请更换",
            (f"**视频号下载**依赖的元宝登录 cookie 已失效，用户此时下载会失败。\n\n"
             f"- 检查时间：{now}\n- 失效详情：{detail}\n- 上次有效：{last_ok}\n"
             f"- 已连续失效：{cur['consecutive_fail']} 次\n\n"
             f"**处理**：登录 https://yuanbao.tencent.com 后 F12 复制整段 Cookie，"
             f"到【管理后台 → 凭证维护 → 腾讯元宝】粘贴保存。"))
        cur["alerted"] = True                  # 记住已告警，恢复时才发『已恢复』
    elif status == "ok" and prev_alerted:
        # 只要曾告警过就发恢复（即使中间夹了 unknown 的一天），发完清除告警态
        pushed = await _push_serverchan("✅ 元宝 cookie 已恢复正常",
                                        f"检查时间：{now}\n\n视频号下载已恢复可用。")
        cur["alerted"] = False

    _save_status(cur)
    return {"ok": status != "expired", "status": status, "detail": detail,
            "last_ok_at": cur["last_ok_at"], "consecutive_fail": cur["consecutive_fail"],
            "pushed": pushed, "trigger": trigger}
