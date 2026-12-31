"""登录会话存储层：Redis 优先 + DB(UserSession) 兜底。

登录态默认存 Redis：
  - 配了 WXV_REDIS_URL：走 Redis（dev/prod 各连自己的实例），TTL 自动过期 + 活跃滑动续期；
  - 没配 WXV_REDIS_URL：回落到 UserSession 表（保持既有 DB 模式无 TTL），同样支持按端会话。
    旧 User.token 仅兼容读取；该用户下次登录时清除，改为新表存储。
业务代码统一经此建/验/销会话，不直接读写 token，底层存储可无痛切换。
仿 app/core/settings_store.py 的既有范式（存储抽象 + .env 兜底 + 惰性依赖）。

会话模型（Redis）：
  sess:{token}  -> "uid|channel"      单条会话（channel ∈ CHANNELS，见下），带 TTL；
                                      兼容旧格式纯 uid（升级前创建的会话，端未知）
  usess:{uid}   -> {token, ...}(SET)  该用户所有有效 token 的集合，带 TTL —— 权威来源
resolve() 命中 sess 后还要校验 token ∈ usess:{uid}，故「顶号/失效」只依赖集合是否移除，
不依赖旧 sess key 是否删净（并发/残留下仍严格生效），从根上避免竞态残留会话。

单点登录开关 single_session（后台『系统设置』可调）：
  开 = 「按端顶号」：网页端 / 桌面端 / 小程序 / App 各占一个席位，某端登录只顶掉该端
       自己的旧会话——四端可同时在线，同一端重复登录仍互顶（防账号共享）；
  关 = 完全多端并存，同一端也可多处同时在线。
  Redis 与 DB 模式均生效。

一次性登录码 handoff（网页 → 桌面端免二次输密码）：
  handoff:{code} -> user_id，短 TTL、单次有效（redeem 时原子取出并删除）。
  网页已登录侧 create_handoff 生成码；桌面端 redeem_handoff 用码换新会话 token。
  无 Redis 时回落进程内字典（仅单进程 dev 有效，多 worker 生产须配 Redis）。
"""
from __future__ import annotations

import logging
import secrets
from typing import Optional

from app.core.config import settings

logger = logging.getLogger("session_store")

_SESS = "sess:"       # sess:{token} -> user_id
_USESS = "usess:"     # usess:{uid}  -> set(token)
_HANDOFF = "handoff:" # handoff:{code} -> user_id（一次性登录码）

_TTL = max(1, int(getattr(settings, "session_ttl_days", 30) or 30)) * 86400

HANDOFF_TTL = 180     # 一次性登录码有效期（秒）
_mem_handoff: dict[str, tuple[int, float]] = {}   # code -> (uid, expiry_ts)；无 Redis 时的进程内兜底

_client = None
_client_ready = False


class SessionBackendError(Exception):
    """会话后端不可用（如 Redis 连接失败）；区别于『token 无效』(resolve 返回 None)。"""


def _redis():
    """惰性单例 Redis 客户端；未配置 WXV_REDIS_URL 时返回 None（走 DB 兜底）。"""
    global _client, _client_ready
    if _client_ready:
        return _client
    url = (getattr(settings, "redis_url", "") or "").strip()
    if url:
        import redis  # 延迟导入：无 Redis 环境（未装 redis 包）也能启动，走 DB 兜底
        _client = redis.from_url(
            url,
            decode_responses=True,
            socket_timeout=3,
            socket_connect_timeout=3,
            health_check_interval=30,
            retry_on_timeout=True,
            protocol=2,   # 强制 RESP2：redis-py 8+ 默认 RESP3 会在连接时发 HELLO，老版 Redis(<6.0) 不支持而报错；本项目命令全兼容 RESP2
        )
    _client_ready = True
    return _client


def _redis_errors():
    import redis
    return (redis.exceptions.RedisError,)


def _gen_token() -> str:
    return secrets.token_urlsafe(32)


# 登录端席位。single_session 开时「按端顶号」以此为粒度：
# 五种来源各自独立；同一客户端重复登录仍互顶（防账号共享）。
# 新增端只要在这里加一个值，并让登录接口把 channel 传上来即可。
#
# 2026-09 补上 "mobile"：App(toolkit-app) 从一开始就在传 channel='mobile'
# （lib/core/config.dart），但这里没登记，被 _norm_channel 收敛成了 "web"——
# 于是开启单点登录后 App 和网页端一直在互相顶号，与 auth_service.dart 的注释相反。
# 它同时也是「按端配下载额度」的键（见 app/core/free_download.py）。
CHANNELS = ("web", "desktop", "miniapp", "mobile", "openapi")


def _norm_channel(channel: str) -> str:
    """把外部传入的 channel 收敛到已知席位；不认识的一律当网页端。

    注意：不能写成「不是 desktop 就是 web」——那样小程序会和网页端共用席位，
    两端互相顶号。新端接入时务必同步加进 CHANNELS。
    """
    c = (channel or "").strip().lower()
    return c if c in CHANNELS else "web"


def _single_session() -> bool:
    """是否按端顶号。默认开启；管理员可显式关闭，允许同端多个会话。"""
    from app.core import settings_store as store
    return store.get_bool("single_session", True)


def using_redis() -> bool:
    """当前是否走 Redis（供运维/健康检查判断）。"""
    return _redis() is not None


def ping() -> bool:
    """探活 Redis；未配或不可达返回 False。"""
    r = _redis()
    if r is None:
        return False
    try:
        return bool(r.ping())
    except Exception:  # noqa: BLE001
        return False


def status() -> dict:
    """登录态后端状态，供 /health 暴露。"""
    if not using_redis():
        return {"session_backend": "db"}
    return {"session_backend": "redis", "redis_ok": ping()}


def create(user_id: int, channel: str = "web") -> str:
    """新建登录会话，返回 token。single_session 开时「按端顶号」：
    只挤掉该用户**同一端**（见 CHANNELS）的旧会话，其它端不受影响——
    各客户端可同时在线，同端重复登录仍互顶（防账号共享）。
    """
    tok = _gen_token()
    uid = str(user_id)
    channel = _norm_channel(channel)
    r = _redis()
    if r is not None:
        try:
            from redis.exceptions import WatchError
            single = _single_session()
            # WATCH 把读取旧会话也纳入事务：并发登录修改集合后必须重读，
            # 避免两个请求都读到同一份旧列表、却各自写入一个新会话。
            for _ in range(10):
                with r.pipeline() as pipe:
                    try:
                        pipe.watch(_USESS + uid)
                        replaced = []
                        if single:
                            for old in pipe.smembers(_USESS + uid):
                                val = pipe.get(_SESS + old) or ""
                                och = val.partition("|")[2]
                                if och == channel or not och:
                                    replaced.append(old)
                        pipe.multi()
                        for old in replaced:
                            pipe.delete(_SESS + old)
                            pipe.srem(_USESS + uid, old)
                        pipe.set(_SESS + tok, f"{uid}|{channel}", ex=_TTL)
                        pipe.sadd(_USESS + uid, tok)
                        pipe.expire(_USESS + uid, _TTL)
                        pipe.execute()
                        return tok
                    except WatchError:
                        continue
            raise SessionBackendError("登录会话更新冲突，请重试")
        except _redis_errors() as e:
            logger.error("redis create session failed: %s", e)
            raise SessionBackendError(str(e)) from e
    from app.core.db import User, UserSession, get_session
    from sqlalchemy import delete
    from sqlmodel import select
    single = _single_session()
    with get_session() as s:
        # MySQL 行锁覆盖读取、删除与插入；同用户跨 worker 登录也串行。
        u = s.exec(select(User).where(User.id == user_id).with_for_update()).first()
        if not u:
            raise SessionBackendError("用户不存在")
        if single:
            s.execute(delete(UserSession).where(
                UserSession.user_id == user_id, UserSession.channel == channel))
        u.token = None  # 旧会话端未知，首次登录后失效，与 Redis 兼容规则一致。
        s.add(u)
        s.add(UserSession(token=tok, user_id=user_id, channel=channel))
        s.commit()
    return tok


def resolve_with_channel(token: str) -> tuple[Optional[int], str]:
    """校验 token → (user_id, 登录端)；无效返回 (None, "")。命中则滑动续期 TTL。

    登录端取自 Redis 会话值或 DB UserSession.channel。
    升级前的老会话（Redis 纯 uid 或 DB User.token）返回空串，重新登录后即记录端。
    """
    if not token:
        return None, ""
    r = _redis()
    if r is not None:
        try:
            raw = r.get(_SESS + token)
            if raw is None:
                return None, ""
            uid, _, channel = raw.partition("|")   # 兼容旧格式纯 uid（channel 为空串）
            if not r.sismember(_USESS + uid, token):
                r.delete(_SESS + token)
                return None, ""
            pipe = r.pipeline()
            pipe.expire(_SESS + token, _TTL)
            pipe.expire(_USESS + uid, _TTL)
            pipe.execute()
            return int(uid), channel
        except _redis_errors() as e:
            logger.error("redis resolve session failed: %s", e)
            raise SessionBackendError(str(e)) from e
    from app.core.db import User, UserSession, get_session
    from sqlmodel import select
    with get_session() as s:
        session = s.get(UserSession, token)
        if session:
            return session.user_id, session.channel
        u = s.exec(select(User).where(User.token == token)).first()
        return (u.id if u else None), ""   # 兼容旧 DB 会话


def resolve(token: str) -> Optional[int]:
    """校验 token → user_id；无效返回 None。命中则滑动续期 TTL。

    只要 user_id 的调用方用这个；要同时知道登录端的用 resolve_with_channel（同一份实现）。
    """
    return resolve_with_channel(token)[0]


def revoke_token(token: str) -> None:
    """注销单个会话（登出当前 token）。"""
    if not token:
        return
    r = _redis()
    if r is not None:
        try:
            raw = r.get(_SESS + token)
            uid = raw.split("|", 1)[0] if raw else ""   # 兼容 "uid|channel" 与旧格式纯 uid
            pipe = r.pipeline()
            pipe.delete(_SESS + token)
            if uid:
                pipe.srem(_USESS + uid, token)   # 仅移除本 token，不影响该用户其它端
            pipe.execute()
            return
        except _redis_errors() as e:
            logger.error("redis revoke token failed: %s", e)
            raise SessionBackendError(str(e)) from e
    from app.core.db import User, UserSession, get_session
    from sqlalchemy import delete
    from sqlmodel import select
    with get_session() as s:
        s.execute(delete(UserSession).where(UserSession.token == token))
        u = s.exec(select(User).where(User.token == token)).first()
        if u:
            u.token = None
            s.add(u)
        s.commit()


def create_handoff(user_id: int) -> str:
    """生成一次性登录码（网页 → 桌面端免二次输密码）。短 TTL、单次有效。"""
    code = secrets.token_hex(4).upper()   # 8 位十六进制，便于复制/手输
    r = _redis()
    if r is not None:
        try:
            r.set(_HANDOFF + code, str(user_id), ex=HANDOFF_TTL)
            return code
        except _redis_errors() as e:
            logger.error("redis create handoff failed: %s", e)
            raise SessionBackendError(str(e)) from e
    import time as _t
    # 兜底：顺手清理过期项，避免字典无界增长
    now = _t.time()
    for k in [k for k, (_, exp) in _mem_handoff.items() if exp < now]:
        _mem_handoff.pop(k, None)
    _mem_handoff[code] = (user_id, now + HANDOFF_TTL)
    return code


def redeem_handoff(code: str) -> Optional[int]:
    """用登录码换取 user_id；无效/过期返回 None。取出即失效（单次有效）。"""
    if not code:
        return None
    code = code.strip().upper()
    r = _redis()
    if r is not None:
        try:
            pipe = r.pipeline()   # 原子取出并删除：单次有效，避免重放
            pipe.get(_HANDOFF + code)
            pipe.delete(_HANDOFF + code)
            val = pipe.execute()[0]
            return int(val) if val else None
        except _redis_errors() as e:
            logger.error("redis redeem handoff failed: %s", e)
            raise SessionBackendError(str(e)) from e
    import time as _t
    item = _mem_handoff.pop(code, None)
    if not item:
        return None
    uid, exp = item
    return uid if exp >= _t.time() else None


def revoke_user(user_id: int) -> None:
    """使某用户全部登录态失效（如管理员改密后强制其重新登录）。"""
    uid = str(user_id)
    r = _redis()
    if r is not None:
        try:
            members = r.smembers(_USESS + uid)
            pipe = r.pipeline()
            for m in members:
                pipe.delete(_SESS + m)
            pipe.delete(_USESS + uid)   # 删集合即令所有 token 失效（resolve 成员校验兜底残留）
            pipe.execute()
            return
        except _redis_errors() as e:
            logger.error("redis revoke user failed: %s", e)
            raise SessionBackendError(str(e)) from e
    from app.core.db import User, UserSession, get_session
    from sqlalchemy import delete
    from sqlmodel import select
    with get_session() as s:
        u = s.exec(select(User).where(User.id == user_id).with_for_update()).first()
        s.execute(delete(UserSession).where(UserSession.user_id == user_id))
        if u and u.token:
            u.token = None
            s.add(u)
        s.commit()
