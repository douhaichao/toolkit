"""Owned, expiring media references. Never accepts caller supplied fetch URLs."""

import asyncio
import secrets
import shutil
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
import httpx
from fastapi import HTTPException
from app.core.config import settings
from app.core import oss
from app.core.db import EphemeralMediaRef
from . import repository as repo, config
from .share_links import HOSTS

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
CACHE = Path(tempfile.gettempdir()) / "toolkit-video-insights"


def validate_source(user, source):
    if source["source_kind"] == "upload":
        return resolve_owned_file(user.id, source["file_id"])
    parsed = urlparse(source["url"])
    if (
        parsed.scheme not in ("http", "https")
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 80, 443)
    ):
        raise HTTPException(422, "无效的平台链接")
    hosts = HOSTS.get(source["platform"], ())
    if not any(
        parsed.hostname == host or (parsed.hostname or "").endswith("." + host)
        for host in hosts
    ):
        raise HTTPException(422, "链接与所选平台不匹配")
    from app.tools import registry

    if registry.get_resolver(source["platform"]) is None:
        raise HTTPException(422, "暂不支持该平台")
    from app.tools.video_rewrite.api import _require_platform_allowed

    with repo.get_session() as s:
        _require_platform_allowed(s, user, source["platform"])


def register_upload(user_id, *, name, url, size, storage_kind):
    if Path(name).name != name:
        raise ValueError("invalid_object_key")
    row = EphemeralMediaRef(
        file_id=secrets.token_hex(24),
        user_id=user_id,
        object_key="ephemeral/" + name,
        media_url=url,
        size=size,
        storage_kind=storage_kind,
        expires_at=datetime.utcnow() + timedelta(hours=24),
    )
    with repo.get_session() as s:
        s.add(row)
        s.commit()
        s.refresh(row)
    return repo.wire({"file_id": row.file_id, "expires_at": row.expires_at})


def resolve_owned_file(user_id, file_id):
    with repo.get_session() as s:
        row = s.get(EphemeralMediaRef, file_id)
    if not row or row.user_id != user_id:
        raise HTTPException(404, "文件不存在")
    if row.deleted or row.expires_at <= datetime.utcnow():
        raise HTTPException(422, "视频已过期，请重新上传")
    if Path(row.object_key).suffix.lower() not in VIDEO_EXT:
        raise HTTPException(422, "请选择视频文件")
    if row.storage_kind == "oss_pending":
        raise HTTPException(422, "视频尚未上传完成")
    if row.size > settings.media_max_mb * 1024 * 1024:
        raise HTTPException(422, "视频文件过大")
    result = row.model_dump()
    if row.storage_kind == "oss":
        result["media_url"] = oss.signed_get_url(row.object_key, expires=3600)
    return result


def probe_duration(path):
    import av

    with av.open(str(path)) as container:
        if not container.streams.video:
            raise ValueError("没有视频轨")
        duration = container.duration
        if duration is None:
            stream = container.streams.video[0]
            duration = (
                float(stream.duration * stream.time_base) * 1_000_000
                if stream.duration and stream.time_base
                else 0
            )
        ms = round(float(duration or 0) / 1000)
    if ms <= 0 or ms > config.value("max_seconds") * 1000:
        raise ValueError("无法确定时长或视频超过时长上限")
    return ms


async def prepare_file(user_id, file_id):
    row = resolve_owned_file(user_id, file_id)
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / (secrets.token_hex(16) + Path(row["object_key"]).suffix)
    source = settings.download_dir / row["object_key"]
    try:
        if source.is_file():
            await asyncio.to_thread(shutil.copyfile, source, path)
        else:
            # URL originated in our storage helper, never from the request.
            async with httpx.AsyncClient(timeout=60, follow_redirects=False) as client:
                async with client.stream("GET", row["media_url"]) as response:
                    response.raise_for_status()
                    count = 0
                    with path.open("wb") as output:
                        async for chunk in response.aiter_bytes(1024 * 1024):
                            count += len(chunk)
                            if count > settings.media_max_mb * 1024 * 1024:
                                raise ValueError("视频文件过大")
                            output.write(chunk)
        duration = await asyncio.to_thread(probe_duration, path)
        with repo.get_session() as s:
            ref = s.get(EphemeralMediaRef, file_id)
            ref.duration_ms = duration
            s.add(ref)
            s.commit()
        return {
            "local_path": str(path),
            "media_url": row["media_url"],
            "duration_ms": duration,
            "expires_at": row["expires_at"],
            "file_id": file_id,
        }
    except BaseException:
        release_local_copy(str(path))
        raise


def release_local_copy(local_path):
    path = Path(local_path).resolve()
    if path.parent != CACHE.resolve():
        raise ValueError("拒绝清理非任务缓存")
    path.unlink(missing_ok=True)
