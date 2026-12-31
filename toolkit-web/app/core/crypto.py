"""敏感配置对称加解密（Fernet）。

用于 setting 表中 is_secret 的项（支付 Secret、Server酱 key 等）：入库前加密、读取时解密。
主密钥来自 .env 的 WXV_SECRET_KEY（自举，不能进库）。复用已在 requirements 里的 cryptography，
不引入新依赖。加密值统一带 'enc:v1:' 前缀，便于识别与兼容历史明文。
"""
from __future__ import annotations

import base64
import hashlib

from app.core.config import settings

_PREFIX = "enc:v1:"
_KDF_SALT = b"xiats-toolkit/setting/v1"   # 固定应用盐：仅提高离线暴力成本，非每条随机盐
_KDF_ITERS = 200_000


def _fernet():
    """按 WXV_SECRET_KEY 派生 Fernet 实例；未配置则返回 None。"""
    key = (settings.secret_key or "").strip()
    if not key:
        return None
    # 任意长度密钥 → PBKDF2-HMAC-SHA256 32 字节 → urlsafe base64，喂给 Fernet。
    # 用 KDF 迭代抬高弱主密钥的离线暴力成本（相比裸 SHA256）。
    dk = hashlib.pbkdf2_hmac("sha256", key.encode("utf-8"), _KDF_SALT, _KDF_ITERS)
    fkey = base64.urlsafe_b64encode(dk)
    from cryptography.fernet import Fernet
    return Fernet(fkey)


def can_encrypt() -> bool:
    """是否已配置主密钥（可加密敏感项）。"""
    return _fernet() is not None


def is_encrypted(value: str) -> bool:
    return bool(value) and value.startswith(_PREFIX)


def encrypt(plain: str) -> str:
    f = _fernet()
    if f is None:
        raise RuntimeError("未配置 WXV_SECRET_KEY，无法加密敏感配置")
    token = f.encrypt((plain or "").encode("utf-8")).decode("ascii")
    return _PREFIX + token


def decrypt(value: str) -> str:
    """解密带前缀的密文；非密文（历史明文）原样返回。"""
    if not value:
        return ""
    if not value.startswith(_PREFIX):
        return value
    f = _fernet()
    if f is None:
        raise RuntimeError("未配置 WXV_SECRET_KEY，无法解密敏感配置")
    from cryptography.fernet import InvalidToken
    try:
        return f.decrypt(value[len(_PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken as e:  # 主密钥被更换等
        raise RuntimeError("敏感配置解密失败（WXV_SECRET_KEY 可能已更换）") from e
