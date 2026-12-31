"""Transactional document/version operations. Callers own the SQLModel session."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.tools.creation.references import Reference, require_project, validate_references, reference_view, require_source
from app.tools.script.models import ScriptDoc, ScriptOperation, ScriptVersion
from app.tools.script.services import adapt


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _fingerprint(action: str, payload: dict) -> str:
    return hashlib.sha256(_json({"action": action, "payload": payload}).encode("utf-8")).hexdigest()


def _operation_id(operation_id: str) -> str:
    if not isinstance(operation_id, str) or not operation_id.strip() or len(operation_id) > 128:
        raise HTTPException(422, "operationId 必须为 1–128 个字符")
    return operation_id


def replay(session: Session, user_id: int, operation_id: str, action: str, payload: dict):
    operation_id = _operation_id(operation_id)
    fingerprint = _fingerprint(action, payload)
    old = session.exec(select(ScriptOperation).where(
        ScriptOperation.user_id == user_id, ScriptOperation.operation_id == operation_id
    )).first()
    if old:
        if old.operation_id != operation_id or old.fingerprint != fingerprint:
            raise HTTPException(409, {"code": "operation_conflict", "message": "operationId 已用于其他请求"})
        return json.loads(old.result_json), fingerprint
    return None, fingerprint


def _finish(session: Session, user_id: int, operation_id: str, action: str,
            fingerprint: str, result: dict, *, commit: bool = True) -> dict:
    session.add(ScriptOperation(user_id=user_id, operation_id=operation_id,
                                action=action, fingerprint=fingerprint, result_json=_json(result)))
    if not commit:
        session.flush()
        return result
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        old = session.exec(select(ScriptOperation).where(
            ScriptOperation.user_id == user_id, ScriptOperation.operation_id == operation_id
        )).first()
        if old and old.operation_id == operation_id and old.fingerprint == fingerprint:
            return json.loads(old.result_json)
        if old:
            raise HTTPException(409, {"code": "operation_conflict", "message": "operationId 已用于其他请求"})
        raise
    return result


def _checked_refs(session: Session, user_id: int, refs: list, project_id: int) -> list[dict]:
    try:
        normalized = [Reference.model_validate(ref).model_dump() for ref in refs]
    except ValidationError as exc:
        raise HTTPException(422, "来源引用格式无效或包含不允许的字段") from exc
    validate_references(session, user_id, normalized)
    for reference in normalized:
        if reference['namespace'] in {'analysis_correction', 'analysis_candidate'}:
            source = require_source(session, user_id, reference)
            if source.project_id != project_id:
                raise HTTPException(404, '校对或候选来源不属于当前作品')
    return normalized


def _body(body: str) -> str:
    if not body or not body.strip():
        raise HTTPException(422, "正文不能为空，请输入内容后保存")
    return body


def _doc(session: Session, user_id: int, doc_id: int, *, lock: bool = False) -> ScriptDoc:
    statement = select(ScriptDoc).where(ScriptDoc.id == doc_id, ScriptDoc.user_id == user_id)
    if lock:
        statement = statement.with_for_update()
    doc = session.exec(statement).first()
    if doc is None:
        raise HTTPException(404, "脚本文档不存在")
    require_project(session, user_id, doc.project_id, allow_archived=True)
    return doc


def _version(session: Session, user_id: int, doc: ScriptDoc, version_id: int) -> ScriptVersion:
    version = session.exec(select(ScriptVersion).where(
        ScriptVersion.id == version_id, ScriptVersion.doc_id == doc.id,
        ScriptVersion.user_id == user_id
    )).first()
    if version is None:
        raise HTTPException(404, "脚本版本不存在")
    return version


def _revision(doc: ScriptDoc, expected_rev: int):
    if doc.rev != expected_rev:
        raise HTTPException(409, {"code": "revision_conflict", "currentRev": doc.rev})


def version_view(doc: ScriptDoc, version: ScriptVersion, session: Session | None = None) -> dict:
    refs = json.loads(version.source_refs_json)
    if session is not None:
        # Legacy snapshots have a namespace but no modern Reference storage scope.
        refs = [
            {**ref, "availability": adapt.availability(session, doc.user_id, ref)}
            if "namespace" in ref and "storage_scope" not in ref
            else reference_view(session, doc.user_id, ref)
            for ref in refs
        ]
    return {
        "versionId": version.id, "docId": doc.id, "projectId": doc.project_id,
        "body": version.body, "parentVersionId": version.parent_version_id,
        "sourceRefs": refs,
        "operation": version.operation, "createdAt": version.created_at.isoformat(),
        "createdBy": version.created_by,
    }


def doc_view(doc: ScriptDoc) -> dict:
    return {
        "docId": doc.id, "projectId": doc.project_id, "title": doc.title,
        "rev": doc.rev, "currentVersionId": doc.current_version_id,
        "archivedAt": doc.archived_at.isoformat() if doc.archived_at else None,
        "createdAt": doc.created_at.isoformat(), "updatedAt": doc.updated_at.isoformat(),
    }


def create_document(session: Session, user_id: int, *, project_id: int, title: str,
                    body: str, operation_id: str, source_refs: list | None = None,
                    operation: str = "manual_create", action: str = "create",
                    request_payload: dict | None = None, _commit: bool = True) -> dict:
    source_refs = source_refs or []
    payload = {"projectId": project_id, "title": title, "body": body, "sourceRefs": source_refs,
               "operation": operation}
    previous, fingerprint = replay(session, user_id, operation_id, action,
                                   request_payload if request_payload is not None else payload)
    if previous is not None:
        return previous
    require_project(session, user_id, project_id)
    _body(body)
    if operation != "legacy_import":
        source_refs = _checked_refs(session, user_id, source_refs, project_id)
    if len(title) > 255:
        raise HTTPException(422, "标题最多 255 个字符")
    doc = ScriptDoc(user_id=user_id, project_id=project_id, title=title.strip() or "未命名脚本")
    session.add(doc)
    session.flush()
    version = ScriptVersion(doc_id=doc.id, user_id=user_id, body=body,
                            source_refs_json=_json(source_refs), operation=operation,
                            created_by=user_id)
    session.add(version)
    session.flush()
    doc.current_version_id = version.id
    session.add(doc)
    result = {**doc_view(doc), "versionId": version.id}
    return _finish(session, user_id, operation_id, action, fingerprint, result, commit=_commit)


def create_document_in_session(session: Session, user_id: int, **kwargs) -> dict:
    """Create an owned script and operation without committing or rolling back the caller.

    Caller owns atomicity and must rollback on any exception. Used by S08
    project derivation; provenance belongs to its checked derivation record.
    """
    return create_document(session, user_id, **kwargs, _commit=False)


def import_document(session: Session, user_id: int, *, project_id: int, source: dict,
                    title: str, operation_id: str) -> dict:
    payload = {"projectId": project_id, "source": source, "title": title}
    previous, _ = replay(session, user_id, operation_id, "import", payload)
    if previous is not None:
        return previous
    require_project(session, user_id, project_id)
    body, source_title, source_ref = adapt.read_source(
        session, user_id, source["namespace"], source["id"], source.get("version"),
        expected_body_sha256=source.get("bodySha256")
    )
    return create_document(session, user_id, project_id=project_id,
                           title=title or source_title or "转入脚本", body=body,
                           operation_id=operation_id, source_refs=[source_ref],
                           operation="legacy_import", action="import", request_payload=payload)


def append_version(session: Session, user_id: int, doc_id: int, *, body: str,
                   expected_rev: int, operation_id: str, parent_version_id: int | None = None,
                   source_refs: list | None = None, operation: str = "manual_save") -> dict:
    source_refs = source_refs or []
    if operation not in ("manual_save", "apply_candidate"):
        raise HTTPException(422, "未知脚本操作")
    payload = {"docId": doc_id, "body": body, "expectedRev": expected_rev,
               "parentVersionId": parent_version_id, "sourceRefs": source_refs,
               "operation": operation}
    previous, fingerprint = replay(session, user_id, operation_id, "append", payload)
    if previous is not None:
        return previous
    doc = _doc(session, user_id, doc_id, lock=True)
    previous, _ = replay(session, user_id, operation_id, "append", payload)
    if previous is not None:
        return previous
    if doc.archived_at:
        raise HTTPException(409, "脚本已归档，请先恢复")
    require_project(session, user_id, doc.project_id)
    _revision(doc, expected_rev)
    _body(body)
    source_refs = _checked_refs(session, user_id, source_refs, doc.project_id)
    parent = parent_version_id or doc.current_version_id
    if parent is not None:
        _version(session, user_id, doc, parent)
    version = ScriptVersion(doc_id=doc.id, user_id=user_id, body=body,
                            parent_version_id=parent, source_refs_json=_json(source_refs),
                            operation=operation, created_by=user_id)
    session.add(version)
    session.flush()
    doc.current_version_id = version.id
    doc.rev += 1
    doc.updated_at = datetime.utcnow()
    session.add(doc)
    result = {"docId": doc.id, "rev": doc.rev, "currentVersionId": version.id,
              "versionId": version.id}
    return _finish(session, user_id, operation_id, "append", fingerprint, result)


def select_version(session: Session, user_id: int, doc_id: int, *, version_id: int,
                   expected_rev: int, operation_id: str) -> dict:
    payload = {"docId": doc_id, "versionId": version_id, "expectedRev": expected_rev}
    previous, fingerprint = replay(session, user_id, operation_id, "select", payload)
    if previous is not None:
        return previous
    doc = _doc(session, user_id, doc_id, lock=True)
    previous, _ = replay(session, user_id, operation_id, "select", payload)
    if previous is not None:
        return previous
    if doc.archived_at:
        raise HTTPException(409, "脚本已归档，请先恢复")
    require_project(session, user_id, doc.project_id)
    _revision(doc, expected_rev)
    _version(session, user_id, doc, version_id)
    doc.current_version_id = version_id
    doc.rev += 1
    doc.updated_at = datetime.utcnow()
    session.add(doc)
    result = {"docId": doc.id, "rev": doc.rev, "currentVersionId": version_id,
              "versionId": version_id}
    return _finish(session, user_id, operation_id, "select", fingerprint, result)


def set_archived(session: Session, user_id: int, doc_id: int, *, archived: bool,
                 expected_rev: int, operation_id: str) -> dict:
    payload = {"docId": doc_id, "archived": archived, "expectedRev": expected_rev}
    previous, fingerprint = replay(session, user_id, operation_id, "archive", payload)
    if previous is not None:
        return previous
    doc = _doc(session, user_id, doc_id, lock=True)
    previous, _ = replay(session, user_id, operation_id, "archive", payload)
    if previous is not None:
        return previous
    _revision(doc, expected_rev)
    if bool(doc.archived_at) == archived:
        raise HTTPException(409, "脚本已处于请求的归档状态")
    if not archived:
        require_project(session, user_id, doc.project_id)
    doc.archived_at = datetime.utcnow() if archived else None
    doc.rev += 1
    doc.updated_at = datetime.utcnow()
    session.add(doc)
    result = {"docId": doc.id, "rev": doc.rev,
              "currentVersionId": doc.current_version_id,
              "archivedAt": doc.archived_at.isoformat() if doc.archived_at else None}
    return _finish(session, user_id, operation_id, "archive", fingerprint, result)


def get_doc(session: Session, user_id: int, doc_id: int) -> dict:
    doc = _doc(session, user_id, doc_id)
    current = _version(session, user_id, doc, doc.current_version_id)
    return {**doc_view(doc), "currentVersion": version_view(doc, current, session)}


def get_version(session: Session, user_id: int, doc_id: int, version_id: int,
                project_id: int | None = None) -> dict:
    doc = _doc(session, user_id, doc_id)
    if project_id is not None and doc.project_id != project_id:
        raise HTTPException(404, "脚本版本不存在")
    return version_view(doc, _version(session, user_id, doc, version_id), session)


def list_docs(session: Session, user_id: int, *, project_id: int | None,
              include_archived: bool, limit: int, offset: int) -> dict:
    if project_id is not None:
        require_project(session, user_id, project_id, allow_archived=True)
    q = select(ScriptDoc).where(ScriptDoc.user_id == user_id)
    if project_id is not None:
        q = q.where(ScriptDoc.project_id == project_id)
    if not include_archived:
        q = q.where(ScriptDoc.archived_at.is_(None))
    rows = session.exec(q.order_by(ScriptDoc.id.desc())).all()
    return {"rows": [doc_view(d) for d in rows[offset:offset + limit]],
            "total": len(rows), "limit": limit, "offset": offset}


def list_versions(session: Session, user_id: int, doc_id: int, *,
                  limit: int, offset: int) -> dict:
    doc = _doc(session, user_id, doc_id)
    rows = session.exec(select(ScriptVersion).where(
        ScriptVersion.doc_id == doc_id, ScriptVersion.user_id == user_id
    ).order_by(ScriptVersion.id.desc())).all()
    return {"rows": [version_view(doc, v, session) for v in rows[offset:offset + limit]],
            "total": len(rows), "limit": limit, "offset": offset}


def get_operation(session: Session, user_id: int, operation_id: str) -> dict:
    row = session.exec(select(ScriptOperation).where(
        ScriptOperation.user_id == user_id, ScriptOperation.operation_id == operation_id
    )).first()
    if row is None or row.operation_id != operation_id:
        raise HTTPException(404, "操作不存在")
    return {"operationId": operation_id, "action": row.action, "result": json.loads(row.result_json)}
