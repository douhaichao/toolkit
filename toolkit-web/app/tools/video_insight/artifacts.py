"""Verified, owner-bound upload sessions for Desktop-derived video artifacts."""

import json
import secrets
from datetime import datetime, timedelta

from sqlmodel import select

from app.core import oss
from app.core.config import settings
from app.core.db import (
    VideoInsightArtifact as Artifact,
    VideoInsightArtifactSession as ArtifactSession,
)
from . import repository as repo
from .artifact_models import ArtifactSessionCreateIn

MAX_ARTIFACT_BYTES = 64 * 1024 * 1024


def _extension(content_type: str) -> str:
    return {
        "image/jpeg": ".jpg",
        "audio/mp4": ".m4a",
        "audio/mpeg": ".mp3",
    }[content_type]


def _session_rows(session_id: str) -> list[Artifact]:
    with repo.get_session() as session:
        return list(
            session.exec(
                select(Artifact)
                .where(Artifact.session_id == session_id)
                .order_by(Artifact.client_id)
            ).all()
        )


def _public_session(row: ArtifactSession, artifacts: list[Artifact]) -> dict:
    uploads = []
    if row.status == "issued":
        for item in artifacts:
            signed = oss.presign_artifact_put(
                key=item.object_key,
                content_type=item.content_type,
                size_bytes=item.size_bytes,
                sha256=item.sha256,
                expires=1800,
            )
            uploads.append(
                {
                    "artifact_id": item.id,
                    "client_id": item.client_id,
                    **signed,
                }
            )
    return repo.wire(
        {
            "id": row.id,
            "status": row.status,
            "expires_at": row.expires_at,
            "uploads": uploads,
        }
    )


def create_artifact_session(user_id: int, request: ArtifactSessionCreateIn) -> dict:
    body = request.model_dump()
    fingerprint = repo.fingerprint(body)
    selected = set(request.upload_client_ids)
    descriptors = [
        item for item in request.manifest.artifacts if item.client_id in selected
    ]
    if sum(item.size_bytes for item in descriptors) > min(
        MAX_ARTIFACT_BYTES, settings.media_max_mb * 1024 * 1024
    ):
        raise ValueError("artifact_bytes_exceeded")
    with repo.locked(f"artifact-user:{user_id}"), repo.get_session() as session:
        old = session.exec(
            select(ArtifactSession).where(
                ArtifactSession.user_id == user_id,
                ArtifactSession.request_id == request.request_id,
            )
        ).first()
        if old:
            if old.manifest_fingerprint != fingerprint:
                raise ValueError("request_conflict")
            rows = session.exec(
                select(Artifact).where(Artifact.session_id == old.id)
            ).all()
            return _public_session(old, list(rows))

        active = session.exec(
            select(ArtifactSession.id)
            .where(
                ArtifactSession.user_id == user_id,
                ArtifactSession.status.in_(["issued", "completed"]),
                ArtifactSession.expires_at > datetime.utcnow(),
            )
            .limit(3)
        ).all()
        if len(active) >= 3:
            raise ValueError("artifact_session_limit")

        session_id = secrets.token_hex(32)
        expires_at = datetime.utcnow() + timedelta(hours=24)
        row = ArtifactSession(
            id=session_id,
            user_id=user_id,
            request_id=request.request_id,
            source_fingerprint=request.manifest.source_fingerprint,
            analysis_depth=request.manifest.analysis_depth,
            purpose=request.purpose,
            status="issued",
            manifest_json=repo.dump(request.manifest.model_dump()),
            manifest_fingerprint=fingerprint,
            expires_at=expires_at,
        )
        session.add(row)
        artifact_rows = []
        for descriptor in descriptors:
            artifact_id = secrets.token_hex(24)
            item = Artifact(
                id=artifact_id,
                session_id=session_id,
                client_id=descriptor.client_id,
                role=descriptor.role,
                object_key=(
                    f"video/insights/{user_id}/{session_id}/{artifact_id}"
                    f"{_extension(descriptor.content_type)}"
                ),
                content_type=descriptor.content_type,
                size_bytes=descriptor.size_bytes,
                sha256=descriptor.sha256,
                timestamp_ms=descriptor.timestamp_ms,
            )
            session.add(item)
            artifact_rows.append(item)
        session.commit()
        return _public_session(row, artifact_rows)


def complete_artifact_session(user_id: int, session_id: str) -> dict:
    with repo.locked(f"artifact:{session_id}"), repo.get_session() as session:
        row = session.get(ArtifactSession, session_id)
        if not row or row.user_id != user_id:
            raise LookupError("not_found")
        if row.expires_at <= datetime.utcnow():
            row.status = "expired"
            session.add(row)
            session.commit()
            raise ValueError("artifact_session_expired")
        artifacts = list(
            session.exec(
                select(Artifact).where(Artifact.session_id == session_id)
            ).all()
        )
        if row.status == "completed":
            return _public_session(row, artifacts)
        if row.status != "issued":
            raise ValueError("artifact_session_unavailable")

    mismatch = False
    for item in artifacts:
        try:
            actual = oss.head_artifact(item.object_key)
        except Exception:
            mismatch = True
            break
        if (
            int(actual.get("size_bytes") or 0) != item.size_bytes
            or str(actual.get("content_type") or "").lower() != item.content_type
            or str(actual.get("sha256") or "").lower() != item.sha256
        ):
            mismatch = True
            break

    with repo.get_session() as session:
        row = session.get(ArtifactSession, session_id)
        if mismatch:
            row.status = "rejected"
        else:
            row.status = "completed"
            row.completed_at = datetime.utcnow()
        session.add(row)
        session.commit()
        session.refresh(row)
    if mismatch:
        for item in artifacts:
            try:
                oss.delete_object(item.object_key)
            except Exception:
                pass
        raise ValueError("artifact_mismatch")
    return _public_session(row, artifacts)


def load_completed_bundle(user_id: int, session_id: str) -> dict:
    with repo.get_session() as session:
        row = session.get(ArtifactSession, session_id)
        if not row or row.user_id != user_id:
            raise LookupError("not_found")
        if row.expires_at <= datetime.utcnow():
            raise ValueError("artifact_session_expired")
        if row.status not in ("completed", "consumed"):
            raise ValueError("artifact_session_not_completed")
        manifest = json.loads(row.manifest_json)
        artifacts = [
            item.model_dump()
            for item in session.exec(
                select(Artifact)
                .where(Artifact.session_id == session_id)
                .order_by(Artifact.client_id)
            ).all()
        ]
    frames = sorted(
        (item for item in artifacts if item["role"] == "visual_frame"),
        key=lambda item: item["timestamp_ms"],
    )
    audio = next(
        (item for item in artifacts if item["role"] == "asr_media"), None
    )
    return {
        "session_id": session_id,
        "purpose": row.purpose,
        "source_fingerprint": row.source_fingerprint,
        "manifest_fingerprint": row.manifest_fingerprint,
        "duration_ms": manifest["duration_ms"],
        "analysis_depth": manifest["analysis_depth"],
        "audio_state": manifest["audio_state"],
        "visual_frames": frames,
        "asr_media": audio,
        "total_bytes": sum(item["size_bytes"] for item in artifacts),
        **(
            {"requested_outputs": manifest["requested_outputs"]}
            if manifest.get("schema_version") == 2
            else {}
        ),
    }


def consume_artifact_session(session, user_id: int, session_id: str, job_id: int):
    row = session.get(ArtifactSession, session_id)
    if not row or row.user_id != user_id:
        raise LookupError("not_found")
    if row.expires_at <= datetime.utcnow():
        raise ValueError("artifact_session_expired")
    if row.status == "consumed":
        raise ValueError("artifact_session_consumed")
    if row.status != "completed" or row.purpose != "official_full":
        raise ValueError("artifact_session_not_completed")
    row.status = "consumed"
    row.consumed_job_id = job_id
    row.consumed_at = datetime.utcnow()
    session.add(row)
    return row


def signed_bundle(user_id: int, session_id: str) -> dict:
    bundle = load_completed_bundle(user_id, session_id)
    return {
        **bundle,
        "visual_frames": [
            {
                "timestamp_ms": item["timestamp_ms"],
                "image_url": oss.signed_get_url(item["object_key"], expires=1800),
            }
            for item in bundle["visual_frames"]
        ],
        "asr_url": (
            oss.signed_get_url(bundle["asr_media"]["object_key"], expires=3600)
            if bundle["asr_media"]
            else ""
        ),
    }


def cyok_asr_source(user_id: int, session_id: str) -> dict:
    bundle = load_completed_bundle(user_id, session_id)
    if bundle["purpose"] != "cyok_asr":
        raise ValueError("artifact_session_wrong_purpose")
    if not bundle["asr_media"]:
        raise ValueError("artifact_audio_missing")
    return {
        "media_url": oss.signed_get_url(
            bundle["asr_media"]["object_key"], expires=3600
        ),
        "duration_ms": bundle["duration_ms"],
        "expires_in": 3600,
    }


def cancel_artifact_session(user_id: int, session_id: str) -> dict:
    with repo.locked(f"artifact:{session_id}"), repo.get_session() as session:
        row = session.get(ArtifactSession, session_id)
        if not row or row.user_id != user_id:
            raise LookupError("not_found")
        if row.status == "consumed":
            raise ValueError("artifact_session_consumed")
        objects = list(
            session.exec(
                select(Artifact).where(Artifact.session_id == session_id)
            ).all()
        )
    for item in objects:
        oss.delete_object(item.object_key)
    with repo.get_session() as session:
        row = session.get(ArtifactSession, session_id)
        for item in session.exec(
            select(Artifact).where(Artifact.session_id == session_id)
        ).all():
            session.delete(item)
        row.status = "expired"
        row.expires_at = datetime.utcnow()
        session.add(row)
        session.commit()
    return {"id": session_id, "status": "expired"}
