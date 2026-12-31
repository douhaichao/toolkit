"""上海地域 OSS（configured storage）中转：源视频上传 + 超分成片转存。

用「平台」AK/SK（复用 oss_access_key_*，同一阿里云主账号），绝不下发客户端——与安装包上传的
oss.py 同源，只是换成上海地域的超分中转桶。桶建议配 24h 生命周期规则自动过期（省存储成本），
故本模块不做 OSS 侧清理，仅保证「30 分钟内把超分临时结果转存到自有 OSS」（官方临时 URL 有效期 30min）。

目录规范（对齐落地方案文档 §2.2）：
  video/source/       待超分 720P 源视频
  video/final-1440p/  超分成片（对外下载）
"""
from __future__ import annotations

import time
from pathlib import Path

from app.core import settings_store as store
from app.core.config import settings

SOURCE_PREFIX = "video/source/"
FINAL_PREFIX = "video/final-1440p/"


class OSSNotConfigured(RuntimeError):
    """上海超分中转 OSS 关键配置缺失。"""


def _cfg() -> dict:
    # AK/SK 复用「应用分发」的 oss_access_key_*（同一主账号）；桶/端点用超分专用项。
    return {
        "key_id": store.get_str("oss_access_key_id", "").strip(),
        "key_secret": store.get_str("oss_access_key_secret", "").strip(),
        "bucket": store.get_str("resolution_oss_bucket", settings.resolution_oss_bucket).strip(),
        "endpoint": store.get_str("resolution_oss_endpoint", settings.resolution_oss_endpoint).strip(),
        "public_base": store.get_str("resolution_oss_public_base", "").strip(),
    }


def is_configured() -> bool:
    c = _cfg()
    return all([c["key_id"], c["key_secret"], c["bucket"], c["endpoint"]])


def _endpoint_url(c: dict) -> str:
    ep = c["endpoint"]
    return ep if ep.startswith(("http://", "https://")) else "https://" + ep


def _public_url(c: dict, key: str) -> str:
    base = c["public_base"]
    if base:
        return base.rstrip("/") + "/" + key
    ep = c["endpoint"].replace("https://", "").replace("http://", "")
    return f"https://{c['bucket']}.{ep}/{key}"


def _bucket():
    c = _cfg()
    if not is_configured():
        raise OSSNotConfigured(
            "视频超清中转 OSS 未配置：请在后台『系统设置 → 应用分发』填写 OSS AccessKeyId/Secret，"
            "并在『视频超清』配置上海地域 Bucket/Endpoint（configured storage / oss-region.example.invalid）")
    try:
        import oss2  # 仅服务端依赖
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("服务端未安装 oss2 依赖：pip install oss2") from e
    auth = oss2.Auth(c["key_id"], c["key_secret"])
    return oss2.Bucket(auth, _endpoint_url(c), c["bucket"]), c


def upload_file(local_path: str, key: str) -> str:
    """把本机源视频上传到上海 OSS 的 key，返回对象公网基址 URL（可能非公共读，取源用 signed_get_url）。"""
    bucket, c = _bucket()
    bucket.put_object_from_file(key, str(local_path))   # 流式，不整包进内存
    return _public_url(c, key)


def signed_get_url(key: str, expires: int = 3600) -> str:
    """生成带签名的临时 GET 直链（有效期 expires 秒）——供阿里云超分服务跨账号拉取源视频。

    用签名而非公共读：无论桶是否公共可读都能拉到，且到期自动失效，更安全。
    """
    bucket, _ = _bucket()
    return bucket.sign_url("GET", key, max(60, expires), slash_safe=True)


def presign_put(key: str, expires: int = 1800) -> str:
    """生成带签名的临时 PUT 直链——供 desktop 把源视频直传上海 OSS（不经服务器中转，省带宽）。

    签名不含 Content-Type：客户端 PUT 时也不要带 Content-Type，二者一致才不会 SignatureDoesNotMatch。
    """
    bucket, _ = _bucket()
    return bucket.sign_url("PUT", key, max(60, expires), slash_safe=True)


def head_size(key: str) -> int:
    """HEAD 对象取字节大小——校验源视频是否直传成功、大小是否合规；对象不存在会抛异常。"""
    bucket, _ = _bucket()
    return int(bucket.head_object(key).content_length)


def transfer_url_to_oss(src_url: str, key: str, tmp_dir: Path, *, timeout: int = 300) -> str:
    """把超分返回的临时直链（30min 有效）转存到自有上海 OSS 的 key，返回可下载的签名直链。

    流式下载到本机临时文件再整文件上传（不整包进内存，护住 2 核 3G 小机），上传后删临时文件。
    """
    import httpx

    tmp_dir.mkdir(parents=True, exist_ok=True)
    tmp = tmp_dir / f"xfer_{int(time.time())}_{abs(hash(src_url)) % 10**8}.mp4"
    try:
        with httpx.stream("GET", src_url, timeout=timeout, follow_redirects=True) as r:
            r.raise_for_status()
            with tmp.open("wb") as f:
                for chunk in r.iter_bytes(1024 * 1024):
                    f.write(chunk)
        bucket, _ = _bucket()
        bucket.put_object_from_file(key, str(tmp))
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
    # 成片对外下载：签名直链（桶 24h 过期，链接有效期设长一点，够 desktop 下载）
    return signed_get_url(key, expires=6 * 3600)
