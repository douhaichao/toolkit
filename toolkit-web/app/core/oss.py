"""阿里云 OSS 上传（服务端专用）：桌面端版本升级安装包直传 OSS，返回公开下载直链。

安全边界：OSS 密钥只在服务端（后台『系统设置 → 应用分发』维护、加密入库），
绝不下发桌面客户端。桌面端只通过 /api/app/version/check 拿到 download_url 后自行下载。
"""
from __future__ import annotations

import hashlib
import re

from app.core import settings_store as store


class OSSNotConfigured(RuntimeError):
    """OSS 关键配置缺失。"""


def _cfg() -> dict:
    return {
        "key_id": store.get_str("oss_access_key_id", "").strip(),
        "key_secret": store.get_str("oss_access_key_secret", "").strip(),
        "bucket": store.get_str("oss_bucket", "").strip(),
        "endpoint": store.get_str("oss_endpoint", "").strip(),
        "prefix": store.get_str("oss_prefix", "").strip(),
        "public_base": store.get_str("oss_public_base", "").strip(),
    }


# 上传必需的四项配置 → 后台字段名（用于精确报缺哪项）。
_REQUIRED = [
    ("key_id", "AccessKeyId"),
    ("key_secret", "AccessKeySecret"),
    ("bucket", "Bucket"),
    ("endpoint", "Endpoint"),
]


def _missing(c: dict) -> list[str]:
    return [label for key, label in _REQUIRED if not c.get(key)]


def is_configured() -> bool:
    return not _missing(_cfg())


def _ensure_configured(c: dict) -> None:
    """未配齐则报错，且**指名缺哪项**（避免 bucket/endpoint 已配却被笼统提示误导）。"""
    miss = _missing(c)
    if miss:
        raise OSSNotConfigured(
            "OSS 未配置：请在后台『系统设置 → 应用分发』填写 " + " / ".join(miss)
            + f"（当前缺：{'、'.join(miss)}；其余项已就绪）")


def _public_url(c: dict, key: str) -> str:
    base = c["public_base"]
    if base:
        return base.rstrip("/") + "/" + key
    ep = c["endpoint"].replace("https://", "").replace("http://", "")
    return f"https://{c['bucket']}.{ep}/{key}"


def _bucket(c: dict):
    try:
        import oss2  # 仅服务端依赖
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("服务端未安装 oss2 依赖：pip install oss2") from e
    ep = c["endpoint"]
    if not ep.startswith(("http://", "https://")):
        ep = "https://" + ep
    auth = oss2.Auth(c["key_id"], c["key_secret"])
    return oss2.Bucket(auth, ep, c["bucket"])


def upload_file(path, key: str) -> str:
    """把本地文件流式上传到桶内指定 key（不套 prefix），返回公网直链。

    供「素材临时直链」等场景在无 OSS 挂载目录的环境（本地开发）直传使用；
    key 请带上与挂载方案一致的目录前缀（如 ephemeral/xxx.mp4），以复用同一套过期清理。
    """
    c = _cfg()
    _ensure_configured(c)
    bucket = _bucket(c)
    with open(path, "rb") as f:
        bucket.put_object(key, f)
    return _public_url(c, key)


def presign_put(
    key: str, *, expires: int = 1800, headers: dict[str, str] | None = None
) -> str:
    """签发只允许上传指定对象的短时 PUT URL。"""
    c = _cfg()
    _ensure_configured(c)
    return _bucket(c).sign_url(
        "PUT", key, max(60, int(expires)), headers=headers or {}, slash_safe=True
    )


def signed_get_url(key: str, *, expires: int = 3600) -> str:
    """签发短时私有对象读取 URL；调用方不得持久化该 URL。"""
    c = _cfg()
    _ensure_configured(c)
    return _bucket(c).sign_url(
        "GET", key, max(60, int(expires)), slash_safe=True
    )


def head_object(key: str) -> dict:
    """返回完成校验所需的对象元数据。"""
    c = _cfg()
    _ensure_configured(c)
    result = _bucket(c).head_object(key)
    headers = getattr(result, "headers", {}) or {}
    return {
        "size_bytes": int(getattr(result, "content_length", 0) or 0),
        "content_type": str(
            getattr(result, "content_type", "")
            or headers.get("Content-Type")
            or headers.get("content-type")
            or ""
        ).split(";", 1)[0].strip().lower(),
    }


def delete_object(key: str) -> None:
    c = _cfg()
    _ensure_configured(c)
    _bucket(c).delete_object(key)


def presign_artifact_put(
    *, key: str, content_type: str, size_bytes: int, sha256: str, expires: int = 1800
) -> dict:
    headers = {
        "Content-Type": content_type,
        "x-oss-meta-sha256": sha256,
        "x-oss-meta-size": str(size_bytes),
    }
    return {
        "put_url": presign_put(key, expires=expires, headers=headers),
        "headers": headers,
    }


def head_artifact(key: str) -> dict:
    c = _cfg()
    _ensure_configured(c)
    bucket = _bucket(c)
    result = bucket.head_object(key)
    headers = getattr(result, "headers", {}) or {}
    digest = hashlib.sha256()
    remote = bucket.get_object(key)
    while True:
        chunk = remote.read(64 * 1024)
        if not chunk:
            break
        digest.update(chunk)
    return {
        "size_bytes": int(getattr(result, "content_length", 0) or 0),
        "content_type": str(
            getattr(result, "content_type", "")
            or headers.get("Content-Type")
            or headers.get("content-type")
            or ""
        ).split(";", 1)[0].strip().lower(),
        # Metadata is signed at upload time, but the digest is recomputed from the
        # derived object so a client cannot claim a hash for different bytes.
        "sha256": digest.hexdigest(),
    }


def get_bytes(key: str) -> bytes:
    """读取桶内指定 key 的完整字节。

    供「上架时把带版本号的包复制成固定名副本」在无 OSS 挂载的环境（本地开发）使用；
    prod 走挂载盘直接读文件，不经这里。
    """
    c = _cfg()
    _ensure_configured(c)
    return _bucket(c).get_object(key).read()


def put_bytes(data: bytes, key: str) -> str:
    """把字节上传到桶内指定 key（不套 prefix），返回公网直链。

    供 public_store 在无 OSS 挂载的环境（本地开发）直传附件；key 请带上与挂载布局一致的
    相对路径（如 xiats/setup.exe、file/xxx.mp4），使 dev 直传的公网 URL 与 prod 挂载完全对齐。
    """
    c = _cfg()
    _ensure_configured(c)
    _bucket(c).put_object(key, data)
    return _public_url(c, key)


def upload_bytes(data: bytes, filename: str, subdir: str = "") -> dict:
    """把安装包字节上传到 OSS 的 {prefix}{subdir}{filename}，返回 {key, url, size, sha256}。

    subdir 为 prefix 下的子目录（如 "win"/"mac"，可留空）；size 为字节数；
    sha256 为文件哈希（供客户端校验完整性）。
    """
    c = _cfg()
    _ensure_configured(c)

    prefix = c["prefix"]
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    sub = (subdir or "").replace("\\", "/").strip("/")
    if sub:
        sub += "/"
    safe_name = filename.replace("\\", "/").split("/")[-1].strip() or "file"
    key = prefix + sub + safe_name

    _bucket(c).put_object(key, data)

    return {
        "key": key,
        "url": _public_url(c, key),
        "size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def strip_version(filename: str) -> str:
    """去掉文件名里的版本号段，得到固定对外文件名。

    例：xiats-toolkit_1.0.5_x64-setup.exe → xiats-toolkit_x64-setup.exe
    仅剥离形如 `_1.0.5` / `-2.3` / `_v1.2.0` 的「至少含一个点」的版本段，
    故 `x64` 等无点标记不受影响。
    """
    name = (filename or "").replace("\\", "/").split("/")[-1].strip()
    return re.sub(r"[_-]v?\d+(?:\.\d+)+", "", name)
