"""系统配置读取层：DB(setting 表) 优先 + .env 兜底 + 进程内缓存 + 敏感项解密。

业务代码统一经此读运营配置（brand/支付/注册开关/探针链接…），不再直接读 settings，
从而后台『系统设置』改动即时生效、迁库即迁配置。仿 app/core/cookies.py 的既有范式。

单进程单 worker 部署（见 Dockerfile CMD 无 --workers）下缓存无需跨进程失效；
set()/invalidate() 负责本进程缓存刷新，seed 与运维『初始化』后也会 invalidate。

【多套部署共用一个库时的例外：WXV_ENV_PINNED_KEYS】
默认 DB 值压过 .env，这样后台改了配置就即时生效。但同一份数据部署成多套
（各跑一个实例、连同一个库）时，site_domain 这类**每套各不相同**的配置
就不能再由 DB 统一决定——否则支付回调地址会指到另一套的域名上去。

当前生产是单实例双域名（site.example.invalid 与 site.example.invalid 反代到同一进程），
只有一份 site_domain，不需要钉；这段留着是为了将来真拆分实例时有据可依。

把这类 key 列进 WXV_ENV_PINNED_KEYS（逗号分隔），该 key 就改为 .env 优先：

    WXV_ENV_PINNED_KEYS=site_domain

被钉住的 key 在后台『系统设置』里仍然可以改、也仍然入库，只是本实例读取时
以 .env 为准（后台页面会显示提示）。不配这个变量时行为完全不变。
"""
from __future__ import annotations

import logging
from datetime import datetime
from threading import Lock
from typing import Any, Optional

from sqlmodel import select

from app.core.config import settings
from app.core.settings_defs import DEF_BY_KEY
from app.core import crypto, secret_guard

logger = logging.getLogger("settings_store")

_cache: dict[str, Any] = {}
_lock = Lock()


def _coerce(typ: str, raw: Any) -> Any:
    if typ == "bool":
        if isinstance(raw, bool):
            return raw
        return str(raw).strip().lower() in ("1", "true", "yes", "on")
    if typ == "float":
        try:
            return float(raw)
        except (TypeError, ValueError):
            return 0.0
    if typ == "int":
        try:
            return int(float(raw))
        except (TypeError, ValueError):
            return 0
    return "" if raw is None else str(raw)


def _env_fallback(key: str) -> Any:
    return getattr(settings, key, None)


def _pinned_keys() -> set[str]:
    """WXV_ENV_PINNED_KEYS 里列出的 key —— 这些走 .env 优先，不受 DB 值影响。"""
    raw = (getattr(settings, "env_pinned_keys", "") or "").strip()
    return {k.strip() for k in raw.split(",") if k.strip()}


def is_env_pinned(key: str) -> bool:
    """该 key 是否被 .env 钉住（多套部署时用于区分各实例的域名等配置）。
    后台『系统设置』据此给出提示，避免运营改了半天不生效还以为是 bug。"""
    value = _env_fallback(key)
    return key in _pinned_keys() and value is not None and str(value).strip() != ""


def _load(key: str, default: Any) -> tuple[Any, bool]:
    """返回 (值, 是否可缓存)。DB 读取失败(表未建/连接抖动)时返回兜底值但不可缓存，
    以免把临时兜底值永久钉在缓存里（表建好/连接恢复后仍读不到真实值）。"""
    # .env 钉住的 key 直接短路，不看 DB —— 多套部署共用一个库时靠它区分各自的域名
    if is_env_pinned(key):
        d0 = DEF_BY_KEY.get(key) or {}
        return _coerce(d0.get("type", "str"), _env_fallback(key)), True

    d = DEF_BY_KEY.get(key)
    typ = d["type"] if d else "str"
    try:
        from app.core.db import get_session, Setting
        with get_session() as s:
            row = s.exec(select(Setting).where(Setting.key == key)).first()
        db_ok = True
    except Exception:  # noqa: BLE001  表未建/连接异常 → 走兜底但不缓存
        row, db_ok = None, False

    if row is not None and (row.value or "") != "":
        raw = row.value
        if d and d.get("is_secret"):
            try:
                if not crypto.is_encrypted(raw):
                    raise ValueError("Secret requires encrypted storage")
                raw = crypto.decrypt(raw)
            except Exception:  # noqa: BLE001  解密失败(主密钥缺失/被轮换) → 回落 .env，并显式告警
                logger.warning("配置项 %s 解密失败，已回落 .env（请检查 WXV_SECRET_KEY）", key)
                return "", False
        return _coerce(typ, raw), True

    # 无行或空值 → .env 兜底（DB 查询成功但无此行时可缓存；查询失败则不缓存）
    fb = _env_fallback(key)
    val = default if fb is None else _coerce(typ, fb)
    return val, db_ok


def get(key: str, default: Any = None) -> Any:
    with _lock:
        if key in _cache:
            return _cache[key]
    val, cacheable = _load(key, default)
    if key in secret_guard.POLICY["sensitive"] or (DEF_BY_KEY.get(key) or {}).get("is_secret"):
        secret_guard.remember(val)
    if cacheable:
        with _lock:
            _cache[key] = val
    return val


def is_configured(key: str) -> bool:
    """该项是否已配置——不解密敏感项（只看 DB 是否有非空 value，或 .env 兜底非空）。"""
    try:
        from app.core.db import get_session, Setting
        with get_session() as s:
            row = s.exec(select(Setting).where(Setting.key == key)).first()
        if row is not None and (row.value or "") != "":
            return True
    except Exception:  # noqa: BLE001
        pass
    fb = _env_fallback(key)
    return fb is not None and str(fb) != ""


def get_str(key: str, default: str = "") -> str:
    v = get(key, default)
    return "" if v is None else str(v)


def feature_enabled(key: str) -> bool:
    """Startup must opt in. An unpinned DB setting may veto the feature."""
    if key not in {"allow_register", "proxy_enabled", "video_upscale_enabled"}:
        return False
    if getattr(settings, key, False) is not True:
        return False
    value, readable = _load(key, False)
    return readable and value is True


def get_bool(key: str, default: bool = False) -> bool:
    return bool(_coerce("bool", get(key, default)))


def get_float(key: str, default: float = 0.0) -> float:
    return float(_coerce("float", get(key, default)))


def invalidate(key: Optional[str] = None) -> None:
    with _lock:
        if key is None:
            _cache.clear()
        else:
            _cache.pop(key, None)


def set_value(key: str, value: str) -> None:
    """后台保存一个配置项。is_secret 的项加密入库；value 传明文。"""
    from app.core.db import get_session, Setting
    d = DEF_BY_KEY.get(key)
    store_val = value or ""
    if d and d.get("is_secret") and store_val:
        secret_guard.remember(store_val)
        store_val = crypto.encrypt(store_val)
    with get_session() as s:
        row = s.exec(select(Setting).where(Setting.key == key)).first()
        if not row:
            row = Setting(key=key)
        row.value = store_val
        row.group = (d or {}).get("group", row.group or "general")
        row.is_secret = bool(d and d.get("is_secret"))
        row.updated_at = datetime.utcnow()
        s.add(row); s.commit()
    invalidate(key)
