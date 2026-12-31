"""Export supported plain MP4 files only."""
from __future__ import annotations

import hashlib
from pathlib import Path

import httpx

from app.core.config import settings


from app.resolve.resolver import ResolvedVideo

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36")


def looks_like_mp4(raw: bytes) -> bool:
    """Only recognize a bounded, plain ISO BMFF MP4 file-type box."""
    if len(raw) < 16 or raw[4:8] != b"ftyp":
        return False
    size = int.from_bytes(raw[:4], "big")
    if size < 16 or size > min(len(raw), 4096) or size % 4:
        return False
    brands = (b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ")
    return raw[8:12] in brands or any(raw[i:i+4] in brands for i in range(16, size, 4))


def export_id_to_name(export_id: str) -> str:
    return hashlib.sha1(export_id.encode()).hexdigest()[:16]


def mark_private_export(export_id: str) -> None:
    """Persist classification before any private bytes can enter the shared cache.

    Keep the marker if a task fails, is deleted, or loses membership. Missing
    task ownership must never turn a previously private file into a public one.
    """
    marker = settings.storage_dir / '.private-downloads' / export_id_to_name(export_id)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch(exist_ok=True)


def is_private_export_name(name: str) -> bool:
    return (settings.storage_dir / '.private-downloads' / name).exists()


def mark_public_export(export_id: str) -> None:
    marker = settings.storage_dir / '.public-downloads' / export_id_to_name(export_id)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch(exist_ok=True)


def is_public_export_name(name: str) -> bool:
    return (settings.storage_dir / '.public-downloads' / name).exists()


def cached_path(export_id: str) -> Path | None:
    p = settings.storage_dir / f"{export_id_to_name(export_id)}.mp4"
    return p if p.exists() else None


async def export(video: ResolvedVideo) -> Path:
    """Download an unrestricted, plain MP4 resource."""
    if video.decode_key is not None:
        raise RuntimeError("Restricted export is unavailable")
    out = settings.storage_dir / f"{export_id_to_name(video.export_id)}.mp4"
    if out.exists():
        return out
    # 目录被清理/挂载覆盖/启动时未建成时自愈，避免 write_bytes 报 ENOENT（No such file or directory）
    out.parent.mkdir(parents=True, exist_ok=True)

    # 流式下载加密文件（直连，不走本地代理）
    data = bytearray()
    headers = {"User-Agent": _UA, "Range": "bytes=0-"}
    last_err: Exception | None = None
    for _ in range(max(1, settings.download_retries)):
        try:
            data = bytearray()
            async with httpx.AsyncClient(timeout=settings.download_timeout,
                                         follow_redirects=True, trust_env=False) as c:
                async with c.stream("GET", video.url, headers=headers) as r:
                    r.raise_for_status()
                    async for chunk in r.aiter_bytes(1 << 16):
                        data += chunk
            break
        except Exception as e:  # noqa: BLE001
            last_err = e
    else:
        raise RuntimeError("Download failed") from None

    raw = bytes(data)
    if looks_like_mp4(raw):
        # 此通道 CDN 直接返回明文 mp4，直存
        out.write_bytes(raw)
        return out
    raise RuntimeError("Expected a plain MP4 file")







