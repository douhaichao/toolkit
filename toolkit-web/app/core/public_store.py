"""公开附件存储：两套后端，同一相对路径 → 同一公网 URL。

  · prod（ECS）：WXV_DIR 是 OSS/持久盘挂载点，写进去即公网可读；URL = WXV_DOMAIN + '/' + rel。
  · dev（本机）：无挂载 → 回落 OSS SDK 直传（app.core.oss）到桶内同一 key(=rel)；
                URL = OSS_PUBLIC_BASE + '/' + rel。只要 WXV_DOMAIN 与 OSS_PUBLIC_BASE 指向
                同一自定义域名（site.example.invalid），dev 直传与 prod 挂载产出的 URL 完全一致。

所有「需要公开下载的附件上传」都应走本模块，不要各处硬编码路径/域名——
换环境只改 .env（prod 配 WXV_DIR/WXV_DOMAIN；dev 配 WXV_OSS_ACCESS_KEY_* + WXV_OSS_PUBLIC_BASE）即可，
业务代码不动。详见 docs/oss/。
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.core.config import settings


class PublicDirNotConfigured(RuntimeError):
    """WXV_DIR / WXV_DOMAIN 未配置。"""


def _root() -> Path:
    d = (settings.dir or "").strip()
    if not d:
        raise PublicDirNotConfigured(
            "WXV_DIR 未配置：请在 .env 设置附件上传目录（ECS 上为 OSS/持久盘挂载点）")
    return Path(d)


def _domain() -> str:
    dom = (settings.domain or "").strip()
    if not dom:
        raise PublicDirNotConfigured(
            "WXV_DOMAIN 未配置：请在 .env 设置公网下载域名")
    return dom.rstrip("/")


def _use_mount() -> bool:
    """prod：走 OSS 挂载目录（写入即公网可读）；dev：无挂载 → 回落 OSS SDK 直传。

    与 video_rewrite._ephemeral_use_mount() 同源判定：仅 prod 且配了挂载目录才走挂载。
    """
    return settings.is_prod and bool((settings.dir or "").strip())


def is_configured() -> bool:
    """挂载（prod）或 OSS SDK（dev）任一就绪即可用。"""
    if (settings.dir or "").strip() and (settings.domain or "").strip():
        return True
    from app.core import oss
    return oss.is_configured()


def _safe_segment(seg: str) -> str:
    """清洗单段路径：去分隔符与危险字符、禁止 '..'，防目录穿越。"""
    seg = (seg or "").replace("\\", "/").split("/")[-1].strip()
    cleaned = "".join(
        "_" if (c in '<>:"|?*\0' or ord(c) < 32) else c
        for c in seg
    ).strip().strip(".")
    if not cleaned or cleaned in (".", ".."):
        return "file"
    return cleaned


def build_rel(*subpath: str) -> str:
    """把若干段拼成清洗后的相对路径（各段独立清洗、'/' 连接）。最后一段通常是文件名。"""
    segs: list[str] = []
    for part in subpath:
        for seg in str(part).replace("\\", "/").split("/"):
            if seg.strip():
                segs.append(_safe_segment(seg))
    if not segs:
        raise ValueError("相对路径为空")
    return "/".join(segs)


def public_url(rel: str) -> str:
    """由相对路径生成公网直链（不落盘，仅拼 URL）。"""
    return _domain() + "/" + rel.lstrip("/")


def save_bytes(data: bytes, *subpath: str) -> dict:
    """把字节保存并暴露为公网直链，返回 {path, rel, url, size, sha256}。

    subpath 各段会做清洗（防穿越），最后一段为文件名。
    例：save_bytes(data, "xiats", "latest", "win", "setup.exe") → rel=xiats/latest/win/setup.exe
      · prod：落盘 {WXV_DIR}/xiats/latest/win/setup.exe（挂载即公网可读）
      · dev ：OSS SDK 直传桶内 key=xiats/latest/win/setup.exe
      两者 url 均为 https://site.example.invalid/xiats/latest/win/setup.exe（域名对齐）。
    """
    rel = build_rel(*subpath)
    sha256 = hashlib.sha256(data).hexdigest()
    if _use_mount():
        dest = _root().joinpath(*rel.split("/"))
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            # ossfs 原地截断覆盖已存在对象常报 EPERM，先删后写创建新对象更稳；删失败不阻断。
            try:
                dest.unlink(missing_ok=True)
            except OSError:
                pass
            dest.write_bytes(data)
            return {"path": str(dest), "rel": rel, "url": public_url(rel),
                    "size": len(data), "sha256": sha256}
        except OSError as mount_err:
            # 挂载盘写入被拒（EPERM/EACCES 等，常见：ossfs 只读挂载 / 未加 -o allow_other /
            # RAM 凭证缺 oss:PutObject / 容器挂载传播丢失 / 重启后未按原参数重挂）——
            # 回退用 OSS SDK 直传到「同一 bucket 的同一 key」：产出对象与公网 URL 完全一致，
            # 保证安装包上传不因挂载抽风而失败（挂载修好后自动仍优先走挂载）。
            from app.core import oss as _oss
            if _oss.is_configured():
                _oss.put_bytes(data, rel)   # key=rel，落到与挂载同一桶同一路径
                return {"path": f"oss-sdk://{rel}", "rel": rel, "url": public_url(rel),
                        "size": len(data), "sha256": sha256}
            raise PublicDirNotConfigured(
                f"写入 OSS 挂载目录失败：{mount_err}。请检查 ECS 上的 ossfs 挂载"
                "（是否只读、是否 -o allow_other、容器挂载传播是否 rshared、RAM 是否有 "
                "oss:PutObject/DeleteObject）；或在后台『系统设置 → 应用分发』配好 OSS "
                "AccessKeyId/Secret/Bucket/Endpoint 以启用 SDK 直传兜底。") from mount_err
    # dev（无挂载）：OSS SDK 直传到同一相对 key
    from app.core import oss
    if not oss.is_configured():
        raise PublicDirNotConfigured(
            "本地开发需配置 OSS 直传：请在 .env.dev 设置 WXV_OSS_ACCESS_KEY_ID / "
            "WXV_OSS_ACCESS_KEY_SECRET / WXV_OSS_PUBLIC_BASE（见 docs/oss/）")
    url = oss.put_bytes(data, rel)
    return {"path": f"oss://{rel}", "rel": rel, "url": url,
            "size": len(data), "sha256": sha256}


def read_rel(rel: str) -> bytes:
    """读回已保存对象的字节（与 save_bytes 的 dev/prod 双后端对称）。"""
    if _use_mount():
        src = _root().joinpath(*rel.split("/"))
        if not src.exists():
            raise FileNotFoundError(f"对象不存在：{rel}")
        return src.read_bytes()
    from app.core import oss
    if not oss.is_configured():
        raise PublicDirNotConfigured(
            "本地开发需配置 OSS 直传才能读取已上传对象：见 docs/oss/")
    return oss.get_bytes(rel)


def copy_rel(src_rel: str, dst_rel: str) -> dict:
    """把已保存的对象复制到另一个相对路径（覆盖目标），返回与 save_bytes 相同的结构。

    用途：版本「上架」时，把带版本号的安装包复制成**固定名**副本，
    使官网的固定下载地址永远指向当前上架的那一版（含回退到旧版的情形）。
    """
    return save_bytes(read_rel(src_rel), dst_rel)


def strip_version(filename: str) -> str:
    """去掉文件名里的版本号段，得到固定对外文件名。

    例：xiats-toolkit_1.0.5_x64-setup.exe → xiats-toolkit_x64-setup.exe
    仅剥离形如 `_1.0.5` / `-2.3` / `_v1.2.0` 的「至少含一个点」的版本段，
    故 `x64` 等无点标记不受影响。
    """
    name = (filename or "").replace("\\", "/").split("/")[-1].strip()
    return re.sub(r"[_-]v?\d+(?:\.\d+)+", "", name)
