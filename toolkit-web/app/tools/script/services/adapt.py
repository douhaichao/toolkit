"""Read-only, owner-checked import of retired workbench results."""
from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException
from sqlmodel import Session, select

from app.core.db import RewriteJob, WbCreation, WbCreationVersion
from app.tools.ad_studio.models import AdProject

NAMESPACES = {"wb", "video_rewrite", "ads"}


def _hash(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def read_source(session: Session, user_id: int, namespace: str, source_id: int,
                expected_version: str | None = None, *, expected_body_sha256: str | None = None) -> tuple[str, str, dict]:
    if namespace not in NAMESPACES or source_id < 1:
        raise HTTPException(422, "不支持的转入来源")
    body = ""
    title = ""
    actual_version = None
    if namespace == "wb":
        row = session.get(WbCreationVersion, source_id)
        owner = session.get(WbCreation, row.creation_id) if row else None
        if row is None or owner is None or owner.user_id != user_id:
            raise HTTPException(404, "来源不存在或不可访问")
        try:
            content = json.loads(row.content_json)
        except (ValueError, TypeError):
            content = {"body": row.content_json}
        if isinstance(content, dict):
            body = content.get("body") or ""
            title = content.get("title") or ""
        actual_version = str(row.id)
    elif namespace == "video_rewrite":
        row = session.get(RewriteJob, source_id)
        if row is None or row.user_id != user_id:
            raise HTTPException(404, "来源不存在或不可访问")
        body = row.rewritten or ""
    else:
        row = session.get(AdProject, source_id)
        if row is None or row.user_id != user_id:
            raise HTTPException(404, "来源不存在或不可访问")
        script = row.script_json or {}
        if isinstance(script, dict):
            body = script.get("voiceover_final") or script.get("voiceover") or ""
            if not body and isinstance(script.get("segments"), list):
                body = "\n".join(
                    segment.get("voiceover", "") for segment in script["segments"]
                    if isinstance(segment, dict) and isinstance(segment.get("voiceover"), str)
                )
        title = row.project_name or ""
    if expected_version is not None and expected_version != actual_version:
        raise HTTPException(409, "来源版本已变化，请重新选择")
    if not isinstance(body, str) or not body.strip():
        raise HTTPException(422, "来源没有可转入正文")
    if expected_body_sha256 is not None and _hash(body) != expected_body_sha256:
        raise HTTPException(409, "来源正文在预览后已变化，请重新预览并选择")
    source_ref = {
        "namespace": namespace, "id": source_id, "version": actual_version,
        "bodySha256": _hash(body), "availability": "available"
    }
    return body, title, source_ref


def availability(session: Session, user_id: int, ref: dict) -> str:
    namespace = ref.get("namespace")
    if namespace not in NAMESPACES:
        return "unknown"
    try:
        body, _, _ = read_source(session, user_id, namespace, ref["id"], ref.get("version"))
    except HTTPException as exc:
        return "missing" if exc.status_code == 404 else "changed"
    return "available" if _hash(body) == ref.get("bodySha256") else "changed"


def list_sources(session: Session,user_id: int,namespace: str,limit: int=25,offset: int=0):
    if namespace=='wb':
        query=select(WbCreationVersion).join(WbCreation,WbCreation.id==WbCreationVersion.creation_id).where(WbCreation.user_id==user_id).order_by(WbCreationVersion.id.desc())
    elif namespace=='video_rewrite':
        query=select(RewriteJob).where(RewriteJob.user_id==user_id).order_by(RewriteJob.id.desc())
    elif namespace=='ads':
        query=select(AdProject).where(AdProject.user_id==user_id).order_by(AdProject.id.desc())
    else:raise HTTPException(422,'不支持的转入来源')
    found=session.exec(query.offset(offset).limit(limit)).all();rows=[]
    for row in found:
        try:body,title,source=read_source(session,user_id,namespace,row.id)
        except HTTPException as exc:
            if exc.status_code in (404,422):continue
            raise
        # Expose text evidence only; never old storage URLs, keys or private paths.
        rows.append({'source':{key:source[key] for key in ('namespace','id','version','bodySha256')},'title':title or f'记录 {row.id}','excerpt':body[:180]})
    return {'rows':rows,'nextOffset':offset+len(found) if len(found)==limit else None}


def preview_source(session: Session,user_id: int,namespace: str,source_id: int):
    body,title,source=read_source(session,user_id,namespace,source_id)
    return {'source':{key:source[key] for key in ('namespace','id','version','bodySha256')},'title':title or f'记录 {source_id}','body':body}
