"""认证：密码哈希（stdlib pbkdf2）+ token 会话 + FastAPI 依赖。"""
from __future__ import annotations

import hashlib
import secrets

from fastapi import Depends, Header, HTTPException
from sqlmodel import select

from datetime import datetime

from app.core.db import ApiKey, User, get_session
from app.core import session_store, user_lock


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000)
    return dk.hex(), salt


def verify_password(password: str, password_hash: str, salt: str) -> bool:
    calc, _ = hash_password(password, salt)
    return secrets.compare_digest(calc, password_hash)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _token_from_header(authorization: str | None, x_token: str | None) -> str | None:
    if x_token:
        return x_token
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def get_client(authorization: str | None = Header(default=None),
               x_token: str | None = Header(default=None),
               x_client: str | None = Header(default=None)) -> str:
    """本次请求来自哪个端：web / desktop / miniapp / mobile。

    判定顺序，**会话优先**：
      1. 登录会话里记的端（各客户端登录时传的 channel，见 session_store.create）——权威，
         客户端改不了，所以按端配额度不会被伪造；
      2. `X-Client` 请求头——**只在会话说不出端时才用**：升级前建的老会话、
         以及**未登录的公开接口**（游客还没有会话，但首页要显示该端的额度）；
      3. 都没有 → "web"。

    第 2 步仅用于未知端的旧会话和游客。Redis 与 DB 新会话都会保存登录端。
    """
    token = _token_from_header(authorization, x_token)
    if token:
        try:
            _, channel = session_store.resolve_with_channel(token)
        except Exception:  # noqa: BLE001 —— Redis 故障不该让「判端」把请求整个搞挂
            channel = ""
        if channel in session_store.CHANNELS and channel != "openapi":
            return channel
    hinted = (x_client or "").strip().lower()
    # Open-platform privileges are granted only by AK/SK-authenticated routes.
    # A login channel or X-Client header must not enable them on workspace APIs.
    return hinted if hinted in session_store.CHANNELS and hinted != "openapi" else "web"


def get_current_user(authorization: str | None = Header(default=None),
                     x_token: str | None = Header(default=None)) -> User:
    token = _token_from_header(authorization, x_token)
    if not token:
        raise HTTPException(status_code=401, detail="未登录")
    uid = session_store.resolve(token)   # Redis 故障抛 SessionBackendError → 全局处理器转 503
    if not uid:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    with get_session() as s:
        user = s.get(User, uid)
        if user and user_lock.is_locked(s, user.id):
            # 403 而不是 401：401 会被前端当成「登录过期」自动跳登录页重试，
            # 用户看不到锁定提示、只会反复撞墙。
            raise HTTPException(status_code=403, detail=user_lock.LOCKED_DETAIL)
    if not user:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return user


def get_current_user_optional(authorization: str | None = Header(default=None),
                              x_token: str | None = Header(default=None)) -> User | None:
    """与 get_current_user 同源，但未登录/登录失效时返回 None 而不是 401。

    用于既要对游客开放、又要按身份增删内容的公开接口（如 /api/tools 对 SVIP 追加视频号）。
    """
    token = _token_from_header(authorization, x_token)
    if not token:
        return None
    try:
        uid = session_store.resolve(token)
    except Exception:  # noqa: BLE001 —— Redis 故障不该让公开接口整个挂掉，按未登录处理
        return None
    if not uid:
        return None
    with get_session() as s:
        user = s.get(User, uid)
        # 锁定账号在「可选登录」的公开接口上按未登录处理：接口照常出游客内容，
        # 但拿不到任何按身份追加的东西（SVIP 工具、会员额度…）。
        return None if user and user_lock.is_locked(s, user.id) else user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user


def _require_active_openapi(user: User, detail_expired: str) -> None:
    """开放平台调用门禁：会员有效（VIP 或 SVIP）即可建密钥、调接口，管理员放行。

    2026-09-26 用户批准的三档口径：游客（未开会员 / 会员过期）只看文档；VIP／SVIP 建 AK/SK 并调用接口。
    2026-10-02 起视频号解析与下载在开放平台同样对 VIP／SVIP 开放；它不靠这道门，而由
    free_download.channels_allowed(level, "openapi") 在 _validate_tool / _check_billing 里单独判定，
    网页等工作区仍只给有效 SVIP。
    """
    if user.is_admin:
        return
    from app.core import billing
    with get_session() as s:
        if not billing.has_all_vip(s, user.id):
            raise HTTPException(status_code=403, detail=detail_expired)


def require_openapi_user(user: User = Depends(get_current_user)) -> User:
    """开放平台门禁（网页侧：新建 API Key）：会员未开通或已过期（非管理员）→ 403。

    查看文档、列出和吊销自己已有的密钥只需登录，不走这道门。
    """
    _require_active_openapi(user, "开通会员后即可创建 API 密钥并调用接口；当前可先查看接口文档")
    return user


def gen_api_credentials() -> tuple[str, str]:
    """生成一对开放平台密钥：key(公开) / secret(私密)。"""
    return "ak_" + secrets.token_hex(12), "sk_" + secrets.token_urlsafe(32)


def get_api_user(x_api_key: str | None = Header(default=None),
                 x_api_secret: str | None = Header(default=None)) -> User:
    """开放平台鉴权：X-Api-Key + X-Api-Secret → 归属用户。"""
    if not x_api_key or not x_api_secret:
        raise HTTPException(status_code=401, detail="缺少 API 凭证（X-Api-Key / X-Api-Secret）")
    with get_session() as s:
        ak = s.exec(select(ApiKey).where(ApiKey.key == x_api_key)).first()
        if not ak or not ak.enabled or not secrets.compare_digest(ak.secret, x_api_secret):
            raise HTTPException(status_code=401, detail="API 凭证无效或已停用")
        ak.last_used_at = datetime.utcnow()
        ak.calls += 1
        s.add(ak); s.commit()
        user = s.get(User, ak.user_id)
        # 账号锁定 → 名下所有 API 凭证同时失效，不必逐个停用
        if user and user_lock.is_locked(s, user.id):
            raise HTTPException(status_code=403, detail=user_lock.LOCKED_DETAIL)
    if not user:
        raise HTTPException(status_code=401, detail="API 凭证归属用户不存在")
    return user


def require_openapi_apiuser(user: User = Depends(get_api_user)) -> User:
    """开放平台门禁（外部 API 调用）：凭证归属用户会员未开通或已过期（非管理员）→ 403。"""
    _require_active_openapi(user, "该 API 凭证所属账号会员已过期或未开通，开放平台接口暂不可用")
    return user
