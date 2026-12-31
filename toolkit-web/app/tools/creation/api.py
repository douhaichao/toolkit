"""Authenticated canonical project identity and selected personal asset catalog."""
from datetime import datetime
import hashlib
import json
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import update, func
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from app.core.auth import get_current_user
from app.core.db import User, get_session
from .models import CreationProject, CreationOperation, CreationAsset
from .references import Reference, require_project, validate_references, reference_view, identity
from .assets import AssetCreate, AssetPatch, validate_asset_source, asset_view

router = APIRouter(prefix='/api/v1/creation', tags=['creation'])


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), default=str).encode()).hexdigest()


def ok(data):
    return {'code': 0, 'data': data}


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class ProjectCreate(Contract):
    operation_id: str = Field(min_length=1, max_length=80, pattern=r'^[A-Za-z0-9_-]+$')
    title: str = Field(min_length=1, max_length=200)
    goal: str = Field(default='', max_length=2000)
    references: list[Reference] = Field(default_factory=list, max_length=100)
    selected_ref: Reference | None = None


class Revision(Contract):
    expected_rev: int = Field(ge=1)


class ProjectPatch(Revision):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    goal: str | None = Field(default=None, max_length=2000)
    references: list[Reference] | None = Field(default=None, max_length=100)
    selected_ref: Reference | None = None


def project_view(session, row):
    view = row.model_dump()
    view['references'] = [reference_view(session, row.user_id, ref) for ref in row.references]
    if row.selected_ref:
        view['selected_ref'] = reference_view(session, row.user_id, row.selected_ref)
    return view


def operation_query(user_id, operation_id):
    return select(CreationOperation).where(CreationOperation.user_id == user_id, CreationOperation.operation_key == fingerprint(operation_id))


def replay(session, user_id, operation, payload_hash, current_read=False):
    if operation.payload_hash != payload_hash:
        raise HTTPException(409, 'operation_id 已用于不同请求，请保留原始请求恢复结果')
    return ok(project_view(session, require_project(session, user_id, operation.project_id, allow_archived=True, current_read=current_read)))


def create_project_in_session(session, user_id: int, body: ProjectCreate) -> dict:
    """Create/recover one intent without committing the caller's transaction."""
    payload = body.model_dump(exclude={'operation_id'})
    payload_hash = fingerprint(payload)
    existing = session.exec(operation_query(user_id, body.operation_id)).first()
    if existing:
        return replay(session, user_id, existing, payload_hash)['data']
    try:
        # A conflicting reservation must not roll back unrelated caller writes.
        with session.begin_nested():
            operation = CreationOperation(user_id=user_id, operation_id=body.operation_id, operation_key=fingerprint(body.operation_id), payload_hash=payload_hash)
            session.add(operation)
            session.flush()
            validate_references(session, user_id, payload['references'], payload['selected_ref'])
            project = CreationProject(user_id=user_id, **payload)
            session.add(project)
            session.flush()
            operation.project_id = project.id
            session.add(operation)
            session.flush()
    except IntegrityError:
        # MySQL REPEATABLE READ needs a current read after the competing commit;
        # a plain SELECT could retain the snapshot from the initial lookup.
        existing = session.exec(operation_query(user_id, body.operation_id).with_for_update(read=True)).first()
        if existing is None:
            raise
        return replay(session, user_id, existing, payload_hash, current_read=True)['data']
    return project_view(session, project)


@router.post('/projects')
def create_project(body: ProjectCreate, user: User = Depends(get_current_user)):
    with get_session() as session:
        result = create_project_in_session(session, user.id, body)
        session.commit()
        return ok(result)


@router.get('/operations/{operation_id}')
def get_operation(operation_id: str, user: User = Depends(get_current_user)):
    with get_session() as session:
        operation = session.exec(operation_query(user.id, operation_id)).first()
        if operation is None:
            raise HTTPException(404, '创建操作不存在')
        return ok({'operation_id': operation.operation_id, 'project': project_view(session, require_project(session, user.id, operation.project_id, allow_archived=True))})


@router.get('/projects')
def list_projects(archived: bool = False, limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0), user: User = Depends(get_current_user)):
    with get_session() as session:
        cond = [CreationProject.user_id == user.id, CreationProject.archived_at.is_not(None) if archived else CreationProject.archived_at.is_(None)]
        total = session.exec(select(func.count(CreationProject.id)).where(*cond)).one()
        rows = session.exec(select(CreationProject).where(*cond).order_by(CreationProject.updated_at.desc(), CreationProject.id.desc()).offset(offset).limit(limit)).all()
        return ok({'rows': [project_view(session, p) for p in rows], 'total': total, 'limit': limit, 'offset': offset})


@router.get('/projects/{project_id}')
def get_project(project_id: int, user: User = Depends(get_current_user)):
    with get_session() as session:
        return ok(project_view(session, require_project(session, user.id, project_id, allow_archived=True)))


def conditional_update(session, model, row, expected_rev, changes):
    result = session.execute(update(model).where(model.id == row.id, model.user_id == row.user_id, model.rev == expected_rev).values(**changes, rev=expected_rev + 1, updated_at=datetime.utcnow()).execution_options(synchronize_session=False))
    if result.rowcount != 1:
        session.rollback()
        raise HTTPException(409, '作品或素材版本已变化，请保留草稿并重新载入')
    session.commit()
    session.refresh(row)


@router.patch('/projects/{project_id}')
def patch_project(project_id: int, body: ProjectPatch, user: User = Depends(get_current_user)):
    with get_session() as session:
        row = require_project(session, user.id, project_id)
        changes = body.model_dump(exclude_unset=True, exclude={'expected_rev'})
        if any(value is None for key, value in changes.items() if key != 'selected_ref'):
            raise HTTPException(422, '作品字段不能为 null')
        if 'references' in changes or 'selected_ref' in changes:
            refs = changes.get('references', row.references)
            selected = changes.get('selected_ref', row.selected_ref)
            validate_references(session, user.id, refs, selected)
        conditional_update(session, CreationProject, row, body.expected_rev, changes)
        return ok(project_view(session, row))


def change_archive(project_id, body, user, archived):
    with get_session() as session:
        row = require_project(session, user.id, project_id, allow_archived=True)
        conditional_update(session, CreationProject, row, body.expected_rev, {'archived_at': datetime.utcnow() if archived else None})
        return ok(project_view(session, row))


@router.post('/projects/{project_id}/archive')
def archive_project(project_id: int, body: Revision, user: User = Depends(get_current_user)):
    return change_archive(project_id, body, user, True)


@router.post('/projects/{project_id}/restore')
def restore_project(project_id: int, body: Revision, user: User = Depends(get_current_user)):
    return change_archive(project_id, body, user, False)


def require_asset(session, user_id, asset_id):
    row = session.get(CreationAsset, asset_id)
    if row is None or row.user_id != user_id:
        raise HTTPException(404, '素材不存在')
    return row


def create_asset_in_session(session, user_id: int, body: AssetCreate) -> dict:
    """Catalog a source without committing the caller's project/output transaction."""
    ref = validate_asset_source(session, user_id, body)
    key = fingerprint(identity(ref))
    query = select(CreationAsset).where(CreationAsset.user_id == user_id, CreationAsset.reference_key == key)
    def duplicate(row):
        if row.fingerprint != body.fingerprint:
            raise HTTPException(409, '内容指纹已变化，请登记新版本')
        return asset_view(session, row)
    existing = session.exec(query).first()
    if existing:
        return duplicate(existing)
    try:
        with session.begin_nested():
            row = CreationAsset(user_id=user_id, reference_key=key, **body.model_dump())
            session.add(row)
            session.flush()
    except IntegrityError:
        existing = session.exec(query.with_for_update(read=True)).first()
        if existing is None:
            raise
        return duplicate(existing)
    return asset_view(session, row)


@router.post('/assets')
def create_asset(body: AssetCreate, user: User = Depends(get_current_user)):
    with get_session() as session:
        result = create_asset_in_session(session, user.id, body)
        session.commit()
        return ok(result)


@router.get('/assets')
def list_assets(name: str = '', kind: str = '', storage_scope: str = '', archived: bool = False, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), user: User = Depends(get_current_user)):
    with get_session() as session:
        cond = [CreationAsset.user_id == user.id, CreationAsset.archived_at.is_not(None) if archived else CreationAsset.archived_at.is_(None)]
        if name:
            cond.append(CreationAsset.name.contains(name, autoescape=True))
        if kind:
            cond.append(CreationAsset.kind == kind)
        if storage_scope:
            if storage_scope not in ('local', 'cloud'):
                raise HTTPException(422, '存储范围无效')
            cond.append(CreationAsset.reference['storage_scope'].as_string() == storage_scope)
        total = session.exec(select(func.count(CreationAsset.id)).where(*cond)).one()
        rows = session.exec(select(CreationAsset).where(*cond).order_by(CreationAsset.updated_at.desc(), CreationAsset.id.desc()).offset(offset).limit(limit)).all()
        return ok({'rows': [asset_view(session, row) for row in rows], 'total': total, 'limit': limit, 'offset': offset})


@router.patch('/assets/{asset_id}')
def patch_asset(asset_id: int, body: AssetPatch, user: User = Depends(get_current_user)):
    with get_session() as session:
        row = require_asset(session, user.id, asset_id)
        changes = body.model_dump(exclude_unset=True, exclude={'expected_rev'})
        if any(v is None for v in changes.values()):
            raise HTTPException(422, '素材字段不能为 null')
        if 'archived' in changes:
            changes['archived_at'] = datetime.utcnow() if changes.pop('archived') else None
        conditional_update(session, CreationAsset, row, body.expected_rev, changes)
        return ok(asset_view(session, row))


@router.get('/assets/{asset_id}/impact')
def asset_impact(asset_id: int, user: User = Depends(get_current_user)):
    with get_session() as session:
        require_asset(session, user.id, asset_id)
        rows = session.exec(select(CreationProject).where(CreationProject.user_id == user.id)).all()
        projects = [{'id': p.id, 'title': p.title, 'archived_at': p.archived_at} for p in rows if any(r['namespace'] == 'creation_asset' and int(r['id']) == asset_id for r in p.references)]
        return ok({'asset_id': asset_id, 'projects': projects})
