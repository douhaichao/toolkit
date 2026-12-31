"""Authenticated HTTP API for ScriptDoc."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from typing import Literal
from pydantic import BaseModel, Field

from app.core.auth import get_current_user
from app.core.db import User, get_session
from app.tools.script.services import documents, adapt

router = APIRouter(prefix="/api/v1/script", tags=["script"])


def ok(data):
    return {"code": 0, "message": "success", "data": data}


class CreateIn(BaseModel):
    projectId: int = Field(gt=0)
    title: str = ""
    body: str
    operationId: str
    sourceRefs: list[dict] = Field(default_factory=list)


class LegacySourceIn(BaseModel):
    namespace: Literal["wb", "video_rewrite", "ads"]
    id: int = Field(gt=0)
    version: str | int | None = None
    bodySha256: str | None = Field(default=None,pattern=r"^[0-9a-f]{64}$")


class ImportIn(BaseModel):
    projectId: int = Field(gt=0)
    source: LegacySourceIn
    title: str = ""
    operationId: str


class AppendIn(BaseModel):
    body: str
    expectedRev: int = Field(ge=1)
    operationId: str
    parentVersionId: int | None = None
    sourceRefs: list[dict] = Field(default_factory=list)
    operation: str = "manual_save"


class SelectIn(BaseModel):
    versionId: int = Field(gt=0)
    expectedRev: int = Field(ge=1)
    operationId: str


class ArchiveIn(BaseModel):
    archived: bool
    expectedRev: int = Field(ge=1)
    operationId: str


@router.post("/docs")
def create_doc(body: CreateIn, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.create_document(
            session, user.id, project_id=body.projectId, title=body.title,
            body=body.body, operation_id=body.operationId, source_refs=body.sourceRefs
        ))


@router.post("/imports")
def import_doc(body: ImportIn, user: User = Depends(get_current_user)):
    source = body.source.model_dump(exclude_none=True)
    if "version" in source:
        source["version"] = str(source["version"])
    with get_session() as session:
        return ok(documents.import_document(
            session, user.id, project_id=body.projectId, source=source,
            title=body.title, operation_id=body.operationId
        ))


@router.get("/docs")
def list_docs(projectId: int | None = None, includeArchived: bool = False,
              limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
              user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.list_docs(
            session, user.id, project_id=projectId, include_archived=includeArchived,
            limit=limit, offset=offset
        ))


@router.get("/docs/{doc_id}")
def get_doc(doc_id: int, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.get_doc(session, user.id, doc_id))


@router.get("/docs/{doc_id}/versions")
def list_versions(doc_id: int, limit: int = Query(50, ge=1, le=100),
                  offset: int = Query(0, ge=0), user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.list_versions(session, user.id, doc_id, limit=limit, offset=offset))


@router.get("/docs/{doc_id}/versions/{version_id}")
def get_doc_version(doc_id: int, version_id: int, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.get_version(session, user.id, doc_id, version_id))


@router.get("/versions/{version_id}")
def get_version(version_id: int, projectId: int, docId: int,
                user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.get_version(session, user.id, docId, version_id, projectId))


@router.post("/docs/{doc_id}/versions")
def append_version(doc_id: int, body: AppendIn, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.append_version(
            session, user.id, doc_id, body=body.body, expected_rev=body.expectedRev,
            operation_id=body.operationId, parent_version_id=body.parentVersionId,
            source_refs=body.sourceRefs, operation=body.operation
        ))


@router.post("/docs/{doc_id}/select")
def select_version(doc_id: int, body: SelectIn, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.select_version(
            session, user.id, doc_id, version_id=body.versionId,
            expected_rev=body.expectedRev, operation_id=body.operationId
        ))


@router.post("/docs/{doc_id}/archive")
def archive_doc(doc_id: int, body: ArchiveIn, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.set_archived(
            session, user.id, doc_id, archived=body.archived,
            expected_rev=body.expectedRev, operation_id=body.operationId
        ))


@router.get("/operations/{operation_id}")
def get_operation(operation_id: str, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(documents.get_operation(session, user.id, operation_id))


@router.get('/legacy-sources')
def legacy_sources(namespace: Literal['wb','video_rewrite','ads'],limit: int=Query(25,ge=1,le=100),offset: int=Query(0,ge=0),user: User=Depends(get_current_user)):
    with get_session() as session:return ok(adapt.list_sources(session,user.id,namespace,limit,offset))

@router.get('/legacy-sources/{namespace}/{source_id}')
def legacy_preview(namespace: Literal['wb','video_rewrite','ads'],source_id: int,user: User=Depends(get_current_user)):
    with get_session() as session:return ok(adapt.preview_source(session,user.id,namespace,source_id))
