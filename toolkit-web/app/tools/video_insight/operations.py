"""Retention deletes actual objects before tombstoning references; wallet audit survives."""

from datetime import datetime, timedelta
from pathlib import Path
from sqlalchemy import delete
from sqlmodel import select
from app.core.config import settings
from app.core.db import (
    EphemeralMediaRef,
    VideoInsightJob,
    VideoInsightStage,
    VideoInsightAttempt,
    VideoInsightArtifactSession,
    VideoInsightArtifact,
)
from app.core import oss
from . import repository as repo, config, media


def delete_object(key, storage_kind):
    if not key.startswith("ephemeral/") or Path(key).name != key.split("/", 1)[1]:
        raise ValueError("invalid_object_key")
    if storage_kind == "oss":
        from app.core import oss

        oss._bucket(oss._cfg()).delete_object(key)
    path = (settings.download_dir / key).resolve()
    if path.parent != (settings.download_dir / "ephemeral").resolve():
        raise ValueError("invalid_cache_path")
    path.unlink(missing_ok=True)


def cleanup_media(now=None):
    now = now or datetime.utcnow()
    deleted = failed = 0
    with repo.get_session() as s:
        refs = s.exec(
            select(EphemeralMediaRef)
            .where(
                EphemeralMediaRef.expires_at <= now, EphemeralMediaRef.deleted == False
            )
            .limit(200)
        ).all()
    for ref in refs:
        try:
            delete_object(ref.object_key, ref.storage_kind)
        except Exception:
            failed += 1
            continue
        with repo.get_session() as s:
            row = s.get(EphemeralMediaRef, ref.file_id)
            row.deleted = True
            row.media_url = ""
            s.add(row)
            s.commit()
        deleted += 1
    if media.CACHE.exists():
        for path in media.CACHE.iterdir():
            if path.is_file() and datetime.fromtimestamp(
                path.stat().st_mtime
            ) < now - timedelta(hours=24):
                media.release_local_copy(str(path))
    return {"deleted": deleted, "failed": failed}


def cleanup_reports(now=None):
    cutoff = (now or datetime.utcnow()) - timedelta(days=config.value("retention_days"))
    with repo.get_session() as s:
        ids = s.exec(
            select(VideoInsightJob.id)
            .where(
                VideoInsightJob.created_at < cutoff,
                VideoInsightJob.status.in_(["success", "failed"]),
            )
            .limit(100)
        ).all()
        if ids:
            for model in (VideoInsightStage, VideoInsightAttempt):
                s.execute(delete(model).where(model.job_id.in_(ids)))
            s.execute(delete(VideoInsightJob).where(VideoInsightJob.id.in_(ids)))
            s.commit()
    return {"reports_deleted": len(ids)}


def cleanup_artifacts(now=None):
    now = now or datetime.utcnow()
    expired = failed = 0
    with repo.get_session() as session:
        ids = session.exec(
            select(VideoInsightArtifactSession.id)
            .where(
                VideoInsightArtifactSession.expires_at <= now,
                VideoInsightArtifactSession.status != "expired",
            )
            .limit(100)
        ).all()
    for session_id in ids:
        with repo.get_session() as session:
            rows = list(session.exec(
                select(VideoInsightArtifact).where(
                    VideoInsightArtifact.session_id == session_id
                )
            ).all())
        try:
            for row in rows:
                oss.delete_object(row.object_key)
        except Exception:
            failed += 1
            continue
        with repo.get_session() as session:
            row = session.get(VideoInsightArtifactSession, session_id)
            if not row:
                continue
            session.execute(
                delete(VideoInsightArtifact).where(
                    VideoInsightArtifact.session_id == session_id
                )
            )
            row.status = "expired"
            session.add(row)
            session.commit()
        expired += 1
    return {"sessions_expired": expired, "failed": failed}
