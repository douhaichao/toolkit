"""Owner-scoped direct uploads for transcript source videos."""

import secrets
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from app.core import oss
from app.core.config import settings
from app.core.db import EphemeralMediaRef
from . import repository as repo


CONTENT_TYPES = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


class UploadCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(ge=0)
    content_type: str = Field(min_length=1, max_length=100)


def _metadata(body: UploadCreateIn) -> tuple[str, str]:
    name = Path(body.filename).name
    suffix = Path(name).suffix.lower()
    content_type = body.content_type.split(";", 1)[0].strip().lower()
    if name != body.filename or suffix not in CONTENT_TYPES:
        raise ValueError("请选择 MP4、MOV 或 WebM 视频")
    if CONTENT_TYPES[suffix] != content_type:
        raise ValueError("视频格式与 Content-Type 不一致")
    if body.size_bytes <= 0:
        raise ValueError("视频文件不能为空")
    if body.size_bytes > settings.media_max_mb * 1024 * 1024:
        raise ValueError("视频文件过大")
    return suffix, content_type


def create_upload(user_id: int, body: UploadCreateIn) -> dict:
    suffix, content_type = _metadata(body)
    file_id = secrets.token_hex(24)
    object_key = f"ephemeral/video-insights/source/{user_id}/{file_id}{suffix}"
    expires_at = datetime.utcnow() + timedelta(hours=24)
    headers = {"Content-Type": content_type}
    put_url = oss.presign_put(object_key, expires=1800, headers=headers)
    row = EphemeralMediaRef(
        file_id=file_id,
        user_id=user_id,
        object_key=object_key,
        media_url="",
        storage_kind="oss_pending",
        size=body.size_bytes,
        expires_at=expires_at,
    )
    with repo.get_session() as session:
        session.add(row)
        session.commit()
    return repo.wire(
        {
            "file_id": file_id,
            "put_url": put_url,
            "headers": headers,
            "expires_at": expires_at,
        }
    )


def complete_upload(user_id: int, file_id: str) -> dict:
    with repo.get_session() as session:
        row = session.get(EphemeralMediaRef, file_id)
        if not row or row.user_id != user_id:
            raise LookupError("not_found")
        if row.deleted or row.expires_at <= datetime.utcnow():
            raise ValueError("视频已过期，请重新上传")
        if row.storage_kind == "oss":
            return repo.wire(
                {
                    "file_id": row.file_id,
                    "size_bytes": row.size,
                    "expires_at": row.expires_at,
                }
            )
        if row.storage_kind != "oss_pending":
            raise ValueError("上传记录状态无效")
        expected_type = CONTENT_TYPES[Path(row.object_key).suffix.lower()]
        metadata = oss.head_object(row.object_key)
        if (
            int(metadata.get("size_bytes") or 0) != row.size
            or str(metadata.get("content_type") or "").lower() != expected_type
        ):
            try:
                oss.delete_object(row.object_key)
            finally:
                row.deleted = True
                session.add(row)
                session.commit()
            raise ValueError("上传文件校验失败，请重新选择视频")
        row.storage_kind = "oss"
        session.add(row)
        session.commit()
        return repo.wire(
            {
                "file_id": row.file_id,
                "size_bytes": row.size,
                "expires_at": row.expires_at,
            }
        )
